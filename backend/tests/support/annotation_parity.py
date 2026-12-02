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
