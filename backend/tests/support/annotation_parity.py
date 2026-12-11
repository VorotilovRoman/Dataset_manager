"""Shared HTTP annotation scenario; also used on actual isolated PostgreSQL."""
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

from tests.integration.test_asset_api import API, AUTH, assert_error, make_image, new_project, upload
from app.domain.annotations import AnnotationError, AppendRevision, ImageLabel


def new_class(client, pid, code="A", kind="both"):
    response = client.post(f"{API}/projects/{pid}/classes", headers=AUTH,
                           json={"name": code, "code": code, "color_hex": "#AABBCC", "kind": kind})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_set(client, pid, aid, name="Defects", kind="mixed"):
    response = client.post(f"{API}/annotation-sets", headers=AUTH, json={
        "project_id": pid, "asset_id": aid, "name": name, "task_kind": kind,
    })
    assert response.status_code == 201, response.text
    assert response.headers["Location"] == f"{API}/annotation-sets/{response.json()['id']}"
    return response.json()


def save(client, sid, payload):
    return client.post(f"{API}/annotation-sets/{sid}/revisions", headers=AUTH, json=payload)


def payload(cid, base=None):
    return {"base_revision_id": base, "operation_id": str(uuid4()),
            "image_labels": [{"class_id": cid}],
            "objects": [{"id": str(uuid4()), "class_id": cid, "kind": "bbox",
                         "geometry": {"x": .5, "y": 1, "width": 11.5, "height": 8}}]}


def exercise_annotation_parity(client):
    pid = new_project(client, "annotation-one")
    other = new_project(client, "annotation-two")
    original = make_image()
    response = upload(client, pid, original)
    assert response.status_code == 201
    aid = response.json()["asset"]["id"]
    cid, foreign = new_class(client, pid), new_class(client, other)
    assert client.get(f"{API}/projects/{pid}/assets/{aid}/annotation-sets").status_code == 401
    first = create_set(client, pid, aid, "  Ａ  ")
    second = create_set(client, pid, aid, "Independent", "classification")
    sid = first["id"]
    assert first["name"] == "A" and first["state"] == "unstarted"
    assert first["latest_revision_id"] is None
    assert_error(client.post(f"{API}/annotation-sets", headers=AUTH, json={
        "project_id": pid, "asset_id": aid, "name": "A", "task_kind": "mixed",
    }), 409, "ANNOTATION_SET_NAME_CONFLICT")
    page = client.get(f"{API}/projects/{pid}/assets/{aid}/annotation-sets?limit=1", headers=AUTH).json()
    assert page["total"] == 2 and len(page["items"]) == 1
    command = payload(cid)
    result = save(client, sid, command)
    assert result.status_code == 201, result.text
    rev1 = result.json()
    assert rev1["revision_no"] == 1 and rev1["parent_revision_id"] is None
    assert rev1["image_labels"] == command["image_labels"] and rev1["objects"] == command["objects"]
    assert rev1["classes_snapshot"][0]["name"] == "A"
    assert save(client, sid, command).json() == rev1
    assert save(client, sid, command).status_code == 200
    changed = {**command, "image_labels": []}
    assert_error(save(client, sid, changed), 409, "OPERATION_ID_CONFLICT")
    assert_error(save(client, sid, payload(cid)), 409, "REVISION_CONFLICT")
    assert_error(save(client, sid, payload(foreign, rev1["id"])), 422, "INVALID_ANNOTATION_CLASS")
    invalid = payload(cid, rev1["id"])
    invalid["objects"][0]["geometry"]["width"] = 12
    assert_error(save(client, sid, invalid), 422, "INVALID_ANNOTATION_GEOMETRY")
    assert save(client, sid, {"image_labels": [], "objects": []}).status_code == 422
    assert_error(save(client, second["id"], payload(cid)), 422, "INVALID_TASK_KIND")
    rename = client.patch(f"{API}/classes/{cid}", headers={**AUTH, "If-Match": '"rev-1"'},
                          json={"name": "Renamed", "color_hex": "#112233"})
    assert rename.status_code == 200, rename.text
    command2 = {**command, "base_revision_id": rev1["id"], "operation_id": str(uuid4())}
    command2["objects"] = [{**command["objects"][0], "geometry": {"x": 1, "y": 2, "width": 3, "height": 4}}]
    result2 = save(client, sid, command2)
    assert result2.status_code == 201, result2.text
    rev2 = result2.json()
    assert rev2["revision_no"] == 2 and rev2["parent_revision_id"] == rev1["id"]
    assert rev2["objects"][0]["id"] == rev1["objects"][0]["id"]
    assert rev2["classes_snapshot"][0]["name"] == "Renamed"
    assert client.get(f"{API}/annotation-revisions/{rev1['id']}", headers=AUTH).json() == rev1
    assert client.get(f"{API}/annotation-sets/{second['id']}", headers=AUTH).json()["state"] == "unstarted"
    history = client.get(f"{API}/annotation-sets/{sid}/revisions", headers=AUTH).json()
    assert history["total"] == 2 and [row["revision_no"] for row in history["items"]] == [2, 1]
    assert client.delete(f"{API}/projects/{pid}/assets/{aid}", headers=AUTH).status_code == 204
    detached = client.get(f"{API}/annotation-sets/{sid}", headers=AUTH).json()
    assert detached["is_editable"] is False
    assert client.get(f"{API}/annotation-revisions/{rev1['id']}", headers=AUTH).json() == rev1
    assert_error(save(client, sid, payload(cid, rev2["id"])), 409, "ASSET_NOT_LINKED")
    assert save(client, sid, command2).status_code == 200
    link = client.post(f"{API}/projects/{pid}/assets/{aid}", headers=AUTH, json={})
    assert link.status_code == 201, link.text
    assert client.delete(f"{API}/classes/{cid}", headers={**AUTH, "If-Match": '"rev-2"'}).status_code == 204
    assert_error(save(client, sid, payload(cid, rev2["id"])), 422, "INVALID_ANNOTATION_CLASS")
    empty = save(client, sid, {"base_revision_id": rev2["id"], "image_labels": [], "objects": []})
    assert empty.status_code == 201, empty.text
    assert client.get(f"{API}/annotation-sets/{sid}", headers=AUTH).json()["state"] == "empty"
    assert client.get(f"{API}/annotation-revisions/{rev1['id']}", headers=AUTH).json() == rev1
    assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == original
    return sid, empty.json()["id"], aid


def exercise_annotation_race(client):
    pid = new_project(client, "annotation-race")
    aid = upload(client, pid, make_image()).json()["asset"]["id"]
    cid = new_class(client, pid)
    sid = UUID(create_set(client, pid, aid)["id"])
    repo = client.app.state.annotations

    def append(_):
        try:
            result = repo.append_revision(sid, AppendRevision(None, (ImageLabel(UUID(cid)),), (), uuid4()))
            return result.revision.revision_no
        except AnnotationError as exc:
            assert exc.code == "REVISION_CONFLICT"
            return exc.status

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(append, range(8)))
    assert results.count(1) == 1 and results.count(409) == 7
    assert repo.list_revisions(sid, 20, 0).total == 1


def exercise_annotation_filters(client):
    from io import BytesIO
    from PIL import Image

    pid = new_project(client, "annotation-filter")
    other = new_project(client, "annotation-filter-other")
    cid, foreign = new_class(client, pid), new_class(client, other)
    ids = []
    for value in (17, 42, 99):
        with Image.new("RGB", (12, 9), (value, 0, 0)) as image, BytesIO() as stream:
            image.save(stream, format="PNG")
            result = upload(client, pid, stream.getvalue(), filename=f"filter-{value}.png")
            assert result.status_code == 201, result.text
            ids.append(result.json()["asset"]["id"])
    unstarted, empty, annotated = ids
    sid = create_set(client, pid, empty)["id"]
    first = save(client, sid, payload(cid))
    assert first.status_code == 201, first.text
    assert save(client, sid, {"base_revision_id": first.json()["id"], "image_labels": [], "objects": []}).status_code == 201
    for name in ("First", "Second"):
        sid = create_set(client, pid, annotated, name)["id"]
        assert save(client, sid, payload(cid)).status_code == 201
    url = f"{API}/projects/{pid}/assets"

    def page(**params):
        response = client.get(url, headers=AUTH, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    assert all("annotation_summary" not in item for item in page()["items"])
    for state, aid, count in (("unstarted", unstarted, 0), ("empty", empty, 1), ("annotated", annotated, 2)):
        result = page(annotation_state=state, include_annotation_summary=True)
        assert result["total"] == 1 and result["items"][0]["asset"]["id"] == aid
        assert result["items"][0]["annotation_summary"] == {
            "state": state, "set_count": count, "saved_set_count": count,
        }
    assert page(class_id=cid)["total"] == 1
    assert page(class_id=cid, annotation_state="empty")["total"] == 0
    assert page(class_id=cid, q="filter", mime_type="image/png", limit=1)["items"][0]["asset"]["id"] == annotated
    assert page(class_id=cid, limit=1, offset=1)["items"] == []
    assert_error(client.get(url, headers=AUTH, params={"class_id": foreign}), 422, "INVALID_ANNOTATION_FILTER")
    assert_error(client.get(f"{API}/assets", headers=AUTH, params={"class_id": cid}), 422, "INVALID_ANNOTATION_FILTER")
    assert client.get(f"{API}/assets", headers=AUTH, params={"project_id": pid, "class_id": cid}).json()["total"] == 1
    assert client.post(f"{API}/projects/{other}/assets/{annotated}", headers=AUTH, json={}).status_code == 201
    assert client.get(f"{API}/projects/{other}/assets", headers=AUTH,
                      params={"annotation_state": "unstarted"}).json()["total"] == 1
    assert client.delete(f"{API}/classes/{cid}", headers={**AUTH, "If-Match": '"rev-1"'}).status_code == 204
    assert page(class_id=cid)["total"] == 1


def exercise_annotation_cross_operations(client):
    """Concurrent operations must have a legal serial outcome, never lost history."""
    from threading import Barrier

    def run_pair(left, right):
        barrier = Barrier(2)
        def invoke(fn):
            barrier.wait(timeout=10)
            return fn()
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(invoke, left)
            b = pool.submit(invoke, right)
            return a.result(timeout=30), b.result(timeout=30)

    def fixture(name):
        pid = new_project(client, "cross-" + name)
        result = upload(client, pid, make_image())
        assert result.status_code == 201, result.text
        aid = result.json()["asset"]["id"]
        cid = new_class(client, pid)
        sid = create_set(client, pid, aid)["id"]
        return pid, aid, cid, sid

    pid, aid, cid, sid = fixture("replay")
    command = payload(cid)
    a, b = run_pair(lambda: save(client, sid, command), lambda: save(client, sid, command))
    assert sorted([a.status_code, b.status_code]) == [200, 201], (a.text, b.text)
    assert a.json() == b.json()
    assert client.get(f"{API}/annotation-sets/{sid}/revisions", headers=AUTH).json()["total"] == 1
    first = a.json()
    other = create_set(client, pid, aid, "Other")["id"]
    a, b = run_pair(lambda: save(client, sid, payload(cid, first["id"])),
                    lambda: save(client, other, payload(cid)))
    assert a.status_code == b.status_code == 201, (a.text, b.text)
    assert a.json()["revision_no"] == 2 and b.json()["revision_no"] == 1
    restored = save(client, sid, {**command, "base_revision_id": a.json()["id"], "operation_id": str(uuid4())})
    assert restored.status_code == 201 and restored.json()["revision_no"] == 3
    assert client.get(f"{API}/annotation-revisions/{first['id']}", headers=AUTH).json() == first

    for action in ("unlink", "archive", "kind", "delete"):
        pid, aid, cid, sid = fixture(action)
        original = save(client, sid, payload(cid))
        assert original.status_code == 201, original.text
        rev = original.json()
        tag = {**AUTH, "If-Match": '"rev-1"'}
        def mutate():
            if action == "unlink":
                return client.delete(f"{API}/projects/{pid}/assets/{aid}", headers=AUTH)
            if action == "archive":
                return client.delete(f"{API}/classes/{cid}", headers=tag)
            if action == "kind":
                return client.patch(f"{API}/classes/{cid}", headers=tag, json={"kind": "image"})
            return client.delete(f"{API}/projects/{pid}", headers=tag)
        a, b = run_pair(lambda: save(client, sid, payload(cid, rev["id"])), mutate)
        expected = {"unlink": 409, "archive": 422, "kind": 422, "delete": 404}[action]
        assert b.status_code == (200 if action == "kind" else 204), b.text
        assert a.status_code in (201, expected), (action, a.text)
        if action == "delete":
            assert client.get(f"{API}/annotation-sets/{sid}", headers=AUTH).status_code == 404
            assert client.get(f"{API}/annotation-revisions/{rev['id']}", headers=AUTH).status_code == 404
            assert save(client, sid, payload(cid, rev["id"])).status_code == 404
        else:
            latest = client.get(f"{API}/annotation-sets/{sid}", headers=AUTH).json()
            assert latest["latest_revision_no"] == (2 if a.status_code == 201 else 1)
            assert save(client, sid, payload(cid, latest["latest_revision_id"])).status_code == expected
            assert client.get(f"{API}/annotation-revisions/{rev['id']}", headers=AUTH).json() == rev
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()


def exercise_sql_annotation_budget(client):
    """Real SQL statements and EXPLAIN, not a timing substitute for 1000-Asset load."""
    from threading import current_thread
    from sqlalchemy import event
    from tests.integration.test_asset_catalog_api import distinct_png

    engine = client.app.state.storage.engine
    pid = new_project(client, "annotation-query-budget")
    cid = new_class(client, pid)
    for i in range(100):
        response = upload(client, pid, distinct_png(1000 + i), filename=f"budget-{i:03}.png")
        assert response.status_code == 201, response.text
        sid = create_set(client, pid, response.json()["asset"]["id"])["id"]
        result = save(client, sid, {"base_revision_id": None, "image_labels": [{"class_id": cid}], "objects": []})
        assert result.status_code == 201, result.text
    statements = []
    # The API budget is independent of the asynchronous Stage 6 job poller.
    # Exclude only this app's actual worker thread, not any SQL by text.
    worker = getattr(client.app.state, "job_executor", None)
    worker_thread = getattr(worker, "_thread", None)
    def record(_conn, _cursor, stmt, params, _ctx, _many):
        if current_thread() is worker_thread:
            return
        if stmt.lstrip().upper().startswith("SELECT"):
            statements.append((stmt, params))
    event.listen(engine, "before_cursor_execute", record)
    explain = None
    try:
        for limit in (1, 20, 100):
            for class_filter, expected in ((False, 3), (True, 4)):
                statements.clear()
                query = {"limit": limit, "annotation_state": "annotated", "include_annotation_summary": True}
                if class_filter:
                    query["class_id"] = cid
                response = client.get(f"{API}/projects/{pid}/assets", headers=AUTH, params=query)
                assert response.status_code == 200, response.text
                page = response.json()
                assert page["total"] == 100 and len(page["items"]) == limit
                assert len(statements) == expected, [stmt for stmt, _ in statements]
                assert all("asset_blobs" not in stmt and "asset_previews" not in stmt for stmt, _ in statements)
                explain = statements[-1]
    finally:
        event.remove(engine, "before_cursor_execute", record)
    statement, parameters = explain
    with engine.connect() as conn:
        prefix = "EXPLAIN QUERY PLAN " if engine.dialect.name == "sqlite" else "EXPLAIN "
        rows = conn.exec_driver_sql(prefix + statement, parameters).all()
        assert rows
        for row in rows:
            print("EXPLAIN", engine.dialect.name, row)
    print("STAGE4 SQL FILTER BUDGET PASS", engine.dialect.name, "3/4 SELECT at limits 1/20/100")


def exercise_annotation_security(client):
    pid = new_project(client, "annotation-security")
    aid = upload(client, pid, make_image()).json()["asset"]["id"]
    cid = new_class(client, pid)
    sid = create_set(client, pid, aid)["id"]
    command = payload(cid)
    rev = save(client, sid, command).json()
    rid = rev["id"]
    path = f"{API}/annotation-sets/{sid}/revisions"
    calls = [
        ("GET", f"{API}/projects/{pid}/assets/{aid}/annotation-sets", None),
        ("POST", f"{API}/annotation-sets", {"project_id": pid, "asset_id": aid, "name": "Unauthorized", "task_kind":"mixed"}),
        ("GET", f"{API}/annotation-sets/{sid}", None),
        ("GET", path, None),
        ("POST", path, payload(cid, rid)),
        ("GET", f"{API}/annotation-revisions/{rid}", None),
    ]
    for method, route, body in calls:
        for headers in ({}, {"Authorization":"Bearer invalid-test-token"}):
            kwargs = {"json":body} if body is not None else {}
            response = client.request(method, route, headers=headers, **kwargs)
            assert response.status_code == 401, (method, route, response.status_code)
            assert response.json().get("request_id")
            assert "invalid-test-token" not in response.text
    for route in (f"{API}/annotation-sets/{sid}", f"{API}/annotation-revisions/{rid}"):
        for method in ("PATCH", "DELETE", "PUT"):
            response = client.request(method, route, headers=AUTH, json={})
            assert response.status_code == 405
    for patch in ({"extra":True}, {"base_revision_id":"invalid"}, {"operation_id":str(uuid4()), "objects":[{"kind":"polygon"}]}):
        response = save(client, sid, {**payload(cid, rid), **patch})
        assert response.status_code == 422, response.text
        assert response.json().get("request_id")
    assert client.get(path, headers=AUTH).json()["total"] == 1
    assert client.get(f"{API}/annotation-revisions/{rid}", headers=AUTH).json() == rev
    # Preflight must be accepted without Bearer; an untrusted origin is rejected.
    cors = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type"}
    allowed = client.options(path, headers=cors)
    assert allowed.status_code == 200
    assert allowed.headers.get("Access-Control-Allow-Origin") == cors["Origin"]
    denied = client.options(path, headers={**cors, "Origin": "https://untrusted.invalid"})
    assert denied.status_code == 400 and "Access-Control-Allow-Origin" not in denied.headers
    malformed = client.post(path, headers={**AUTH, "Content-Type": "application/json"}, content=b"{")
    assert malformed.status_code == 422 and malformed.json().get("request_id")
    assert client.get(path, headers=AUTH).json()["total"] == 1


def exercise_annotation_display(client):
    """The same protected display route used by both editors, on every provider."""
    from io import BytesIO
    from PIL import Image

    pid = new_project(client, "annotation-display-grid")
    cid = new_class(client, pid)
    cases = []
    with Image.new("RGB", (15, 9), (30, 70, 110)) as im, BytesIO() as stream:
        im.putpixel((0, 0), (240, 20, 10))
        exif = im.getexif()
        exif[274] = 6  # rotate 90° for conventional viewers, not for original-pixel annotation
        im.save(stream, "JPEG", exif=exif)
        cases.append(("orientation.jpg", "image/jpeg", stream.getvalue()))
    with Image.new("RGB", (15, 9), (20, 50, 100)) as first, Image.new("RGB", (15, 9), (200, 30, 10)) as second, BytesIO() as stream:
        first.putpixel((0, 0), (1, 2, 3))
        first.save(stream, "TIFF", save_all=True, append_images=[second])
        cases.append(("multi.tiff", "image/tiff", stream.getvalue()))

    for name, mime, original in cases:
        response = upload(client, pid, original, filename=name, mime=mime)
        assert response.status_code == 201, response.text
        asset = response.json()["asset"]
        aid = asset["id"]
        assert (asset["width"], asset["height"]) == (15, 9)
        display = client.get(f"{API}/assets/{aid}/display", headers=AUTH)
        assert display.status_code == 200
        with Image.open(BytesIO(original)) as source, Image.open(BytesIO(display.content)) as rendered:
            source.seek(0)
            assert rendered.format == "PNG" and rendered.size == source.size
            assert rendered.convert("RGB").tobytes() == source.convert("RGB").tobytes()
        sid = create_set(client, pid, aid, "Original grid")["id"]
        command = payload(cid)
        command["objects"][0]["geometry"] = {"x":14,"y":8,"width":1,"height":1}
        saved = save(client, sid, command)
        assert saved.status_code == 201 and saved.json()["objects"] == command["objects"]
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == original
    print("STAGE4 ANNOTATION DISPLAY ORIGINAL GRID PASS", flush=True)


def exercise_sql_annotation_phase_rollback(client):
    """Raise after real SQL writes, including audit, on each isolated SQL engine."""
    import pytest
    from sqlalchemy import event, select
    from app.domain.annotations import Geometry, ObjectAnnotation
    from app.storage.sql import models

    pid = new_project(client, "annotation-phase-rollback")
    aid = upload(client, pid, make_image()).json()["asset"]["id"]
    cid = new_class(client, pid)
    sid = create_set(client, pid, aid)["id"]
    first = save(client, sid, payload(cid))
    assert first.status_code == 201
    first = first.json()
    repo = client.app.state.annotations
    tables = (models.annotation_sets, models.annotation_revisions, models.image_labels,
              models.object_annotations, models.audit_events)

    def snapshot():
        with repo.engine.connect() as conn:
            return {t.name: sorted((dict(row) for row in conn.execute(select(t)).mappings()),
                                   key=repr) for t in tables}

    before = snapshot()
    operation = uuid4()
    command = AppendRevision(UUID(first["id"]), (ImageLabel(UUID(cid)),),
                            (ObjectAnnotation(UUID(first["objects"][0]["id"]), UUID(cid),
                                              Geometry(1, 1, 2, 2)),), operation)

    class InjectedFailure(RuntimeError):
        pass

    for table in (models.annotation_revisions, models.image_labels, models.object_annotations,
                  models.annotation_sets, models.audit_events):
        fired = []
        def after_execute(conn, clauseelement, multiparams, params, execution_options, result):
            if getattr(clauseelement, "table", None) is table and (
                    getattr(clauseelement, "is_insert", False) or getattr(clauseelement, "is_update", False)):
                fired.append(table.name)
                raise InjectedFailure(table.name)
        event.listen(repo.engine, "after_execute", after_execute)
        try:
            with pytest.raises(InjectedFailure, match=table.name):
                repo.append_revision(UUID(sid), command)
        finally:
            event.remove(repo.engine, "after_execute", after_execute)
        assert fired == [table.name]
        assert snapshot() == before, table.name
        assert client.get(f"{API}/annotation-revisions/{first['id']}", headers=AUTH).json() == first
        assert client.get(f"{API}/annotation-sets/{sid}", headers=AUTH).json()["latest_revision_id"] == first["id"]
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()
        print(f"STAGE4 SQL ROLLBACK {repo.engine.dialect.name} {table.name} PASS", flush=True)
    from sqlalchemy.exc import OperationalError
    fired = []
    def operational_failure(conn, clauseelement, multiparams, params, execution_options, result):
        if getattr(clauseelement, "table", None) is models.audit_events and getattr(clauseelement, "is_insert", False):
            fired.append(True)
            raise OperationalError("test-only injected after audit INSERT", {}, OSError("temporary SQL failure"))
    event.listen(repo.engine, "after_execute", operational_failure)
    try:
        body = {"base_revision_id": first["id"], "operation_id": str(operation),
                "image_labels": [{"class_id": cid}],
                "objects": [{"id": first["objects"][0]["id"], "class_id": cid, "kind": "bbox",
                             "geometry": {"x":1,"y":1,"width":2,"height":2}}]}
        response = save(client, sid, body)
        assert_error(response, 503, "ANNOTATION_STORAGE_UNAVAILABLE")
    finally:
        event.remove(repo.engine, "after_execute", operational_failure)
    assert fired == [True] and snapshot() == before
    result = repo.append_revision(UUID(sid), command)
    assert result.created
    replay = repo.append_revision(UUID(sid), command)
    assert not replay.created and replay.revision == result.revision
    assert repo.list_revisions(UUID(sid), 20, 0).total == 2
