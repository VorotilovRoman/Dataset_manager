"""Exact counts and query budgets on SQLite, PostgreSQL, fake and real S3."""
from uuid import uuid4

from sqlalchemy import event, update

from app.storage.sql import models

from tests.contract.test_s3_storage import MemoryS3Client
from tests.integration.test_s3_asset_api import s3_client
from tests.integration.test_asset_api import API, AUTH, assert_error, make_client, make_image, new_project, upload
from tests.integration.test_dataset_items import _create, _put
from tests.integration.test_dataset_publication import _command, _publish
from tests.support.annotation_parity import create_set, new_class, payload, save


def _get(client, url):
    response = client.get(url + "/stats", headers=AUTH)
    assert response.status_code == 200, response.text
    data = response.json()
    assert response.headers["ETag"] == f'"rev-{data["revision"]}"'
    assert response.headers["Cache-Control"] == "no-store"
    return data


def _counts(images=0, unstarted=0, empty=0, annotated=0, image_labels=0, bboxes=0, original_bytes=0):
    return dict(images=images, unstarted=unstarted, empty=empty, annotated=annotated,
                image_labels=image_labels, bboxes=bboxes, original_bytes=original_bytes)


def _class(images=0, image_labels=0, bboxes=0):
    return dict(images=images, image_labels=image_labels, bboxes=bboxes)


def exercise_statistics(client):
    pid = new_project(client, "stats-" + uuid4().hex)
    assets, sizes = [], []
    for fmt, ext, mime in (("PNG", "png", "image/png"), ("TIFF", "tiff", "image/tiff"),
                           ("JPEG", "jpg", "image/jpeg")):
        raw = make_image(fmt)
        result = upload(client, pid, raw, filename="stats." + ext, mime=mime)
        assert result.status_code in (200, 201), result.text
        assets.append(result.json()["asset"]["id"])
        sizes.append(len(raw))
    aid, aid2, aid3 = assets
    c1, c2 = new_class(client, pid, "A"), new_class(client, pid, "B")
    sid, sid2 = create_set(client, pid, aid)["id"], create_set(client, pid, aid2)["id"]
    command = payload(c1)
    geometry = command["objects"][0]["geometry"]
    command["objects"].extend({"id": str(uuid4()), "class_id": cid, "kind": "bbox",
                               "geometry": geometry} for cid in (c1, c2))
    first = save(client, sid, command)
    assert first.status_code == 201, first.text
    rid = first.json()["id"]
    blank = {"base_revision_id": None, "operation_id": str(uuid4()), "image_labels": [], "objects": []}
    neg = save(client, sid2, blank)
    assert neg.status_code == 201, neg.text
    did, items_url = _create(client, pid)
    url = items_url.removesuffix("/items")
    assert client.get(url + "/stats").status_code == 401
    assert_error(client.get(f"{API}/dataset-versions/{uuid4()}/stats", headers=AUTH), 404, "NOT_FOUND")
    zero = _get(client, url)
    assert zero["totals"] == _counts() and zero["classes"] == []
    assert zero["splits"] == {s: _counts() for s in ("train", "val", "test", "unassigned")}
    entries = [{"asset_id": aid, "annotation_revision_id": rid, "split": "train"},
               {"asset_id": aid2, "annotation_revision_id": neg.json()["id"], "split": "val"},
               {"asset_id": aid3, "split": "unassigned"}]
    assert _put(client, items_url, 1, entries).status_code == 200
    draft = _get(client, url)
    assert draft["totals"] == _counts(3, 1, 1, 1, 1, 3, sum(sizes))
    assert draft["splits"] == {"train": _counts(1, 0, 0, 1, 1, 3, sizes[0]),
                              "val": _counts(1, 0, 1, 0, 0, 0, sizes[1]),
                              "test": _counts(),
                              "unassigned": _counts(1, 1, 0, 0, 0, 0, sizes[2])}
    expected = []
    for cid, labels, boxes in ((c1, 1, 2), (c2, 0, 1)):
        expected.append({"class_id": cid, **_class(1, labels, boxes),
                         "splits": {"train": _class(1, labels, boxes), "val": _class(),
                                    "test": _class(), "unassigned": _class()}})
    assert draft["classes"] == sorted(expected, key=lambda c: c["class_id"])
    # Latest content must not affect the pinned statistics.
    newer = save(client, sid, {**blank, "base_revision_id": rid, "operation_id": str(uuid4())})
    assert newer.status_code == 201, newer.text
    assert _get(client, url) == draft
    entries[-1]["split"] = "test"
    assert _put(client, items_url, 2, entries).status_code == 200
    result = _publish(client, url, _command(3, True))
    assert result.status_code == 200, result.text
    published = _get(client, url)
    assert published["state"] == "published" and published["revision"] == 4
    assert published["totals"] == draft["totals"] and published["classes"] == draft["classes"]
    assert published["splits"]["test"] == draft["splits"]["unassigned"]
    assert published["splits"]["unassigned"] == _counts()
    # Archived class, unlink and next-draft edits do not change history.
    assert client.delete(f"{API}/classes/{c1}", headers={**AUTH, "If-Match": '"rev-1"'}).status_code == 204
    durl = f"{API}/datasets/{did}"
    parent = client.get(durl, headers=AUTH).json()
    next_version = client.post(durl + "/versions", headers=AUTH, json={"expected_revision": parent["revision"]})
    assert next_version.status_code == 201, next_version.text
    next_url = f"{API}/dataset-versions/{next_version.json()['id']}"
    assert _put(client, next_url + "/items", 1, []).status_code == 200
    assert _get(client, next_url)["totals"] == _counts()
    assert client.delete(f"{API}/projects/{pid}/assets/{aid}", headers=AUTH).status_code == 204
    parent = client.get(durl, headers=AUTH).json()
    assert client.delete(durl + f"?expected_revision={parent['revision']}", headers=AUTH).status_code == 204
    assert _get(client, url) == published
    return url, published


def assert_sql_budget(client, url, expected):
    from threading import current_thread

    engine = client.app.state.datasets.engine
    statements = []
    # Count API SQL, excluding only the actual background job worker.
    worker = getattr(client.app.state, "job_executor", None)
    worker_thread = getattr(worker, "_thread", None)
    def record(conn, cursor, statement, parameters, context, executemany):
        if current_thread() is not worker_thread:
            statements.append(statement.lower())
    event.listen(engine, "before_cursor_execute", record)
    try:
        assert _get(client, url) == expected
    finally:
        event.remove(engine, "before_cursor_execute", record)
    selects = [s for s in statements if s.lstrip().startswith("select")]
    assert len(selects) <= 6, statements
    assert not any("asset_blobs" in s or "asset_previews" in s for s in statements)
    assert not any(s.lstrip().startswith(("insert", "update", "delete")) for s in statements)


def assert_s3_budget(client, url, expected, monkeypatch):
    s3 = client.app.state.storage.client
    def forbidden(*args, **kwargs):
        raise AssertionError("Statistics must not read or mutate S3 objects")
    with monkeypatch.context() as local:
        for name in ("get_object", "put_object", "delete_object"):
            local.setattr(s3, name, forbidden)
        assert _get(client, url) == expected


def test_sqlite_statistics_restart_and_budget(tmp_path):
    with make_client(tmp_path) as client:
        url, expected = exercise_statistics(client)
        assert_sql_budget(client, url, expected)
    with make_client(tmp_path) as client:
        assert_sql_budget(client, url, expected)


def test_fake_s3_statistics_restart_and_budget(monkeypatch):
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        url, expected = exercise_statistics(client)
        assert_s3_budget(client, url, expected, monkeypatch)
    with s3_client(monkeypatch, fake) as client:
        assert_s3_budget(client, url, expected, monkeypatch)


def test_sqlite_statistics_rejects_malformed_persisted_pin(tmp_path):
    """Simulate external corruption that bypasses foreign key constraints."""
    with make_client(tmp_path) as client:
        pid = new_project(client, "stats-corrupt-pin")
        result = upload(client, pid, make_image())
        assert result.status_code == 201, result.text
        aid = result.json()["asset"]["id"]
        _, items_url = _create(client, pid)
        assert _put(client, items_url, 1, [{"asset_id": aid, "split": "train"}]).status_code == 200
        url = items_url.removesuffix("/items")
        valid = _get(client, url)
        table = models.dataset_items
        engine = client.app.state.datasets.engine
        with engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
            try:
                conn.execute(update(table).where(table.c.version_id == valid["version_id"])
                             .values(annotation_revision_id="not-a-uuid"))
                conn.commit()
            finally:
                conn.rollback()
                conn.exec_driver_sql("PRAGMA foreign_keys=ON")
                conn.commit()
        try:
            assert_error(client.get(url + "/stats", headers=AUTH),
                         503, "DATASET_STORAGE_UNAVAILABLE")
        finally:
            with engine.begin() as conn:
                conn.execute(update(table).where(table.c.version_id == valid["version_id"])
                             .values(annotation_revision_id=None))
        assert _get(client, url) == valid
