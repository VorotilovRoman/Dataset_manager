"""Real SQLite HTTP and repository acceptance for the first Stage 4 slice."""
from uuid import UUID

import pytest
from sqlalchemy import func, select

from app.domain.annotations import AppendRevision, ImageLabel
from app.storage.sql import models
from tests.integration.test_asset_api import API, AUTH, make_client, make_image, new_project, upload
from tests.support.annotation_parity import create_set, exercise_annotation_parity, exercise_annotation_race, new_class


def test_annotation_rest_parity_and_restart(tmp_path):
    with make_client(tmp_path) as client:
        sid, rid, aid = exercise_annotation_parity(client)
        revision = client.get(f"{API}/annotation-revisions/{rid}", headers=AUTH).json()
    with make_client(tmp_path) as client:
        assert client.get(f"{API}/annotation-revisions/{rid}", headers=AUTH).json() == revision
        assert client.get(f"{API}/annotation-sets/{sid}", headers=AUTH).json()["latest_revision_id"] == rid
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()


def test_concurrent_first_save_one_winner(tmp_path):
    with make_client(tmp_path) as client:
        exercise_annotation_race(client)


def test_failed_audit_rolls_back_everything(tmp_path, monkeypatch):
    with make_client(tmp_path) as client:
        pid = new_project(client, "annotation-rollback")
        aid = upload(client, pid, make_image()).json()["asset"]["id"]
        cid = new_class(client, pid)
        sid = UUID(create_set(client, pid, aid)["id"])
        repo = client.app.state.annotations

        def failure(*args):
            raise RuntimeError("synthetic audit failure")

        with monkeypatch.context() as patch:
            patch.setattr(repo, "_audit", failure)
            with pytest.raises(RuntimeError, match="synthetic"):
                repo.append_revision(sid, AppendRevision(None, (ImageLabel(UUID(cid)),), ()))
        assert repo.get_set(sid).latest_revision_id is None
        assert repo.list_revisions(sid, 20, 0).total == 0
        with repo.engine.connect() as conn:
            for table in (models.annotation_revisions, models.image_labels, models.object_annotations):
                assert conn.scalar(select(func.count()).select_from(table)) == 0


def test_json_limit_before_route(tmp_path):
    with make_client(tmp_path, max_annotation_json_bytes=1024) as client:
        pid = new_project(client, "annotation-limit")
        aid = upload(client, pid, make_image()).json()["asset"]["id"]
        sid = create_set(client, pid, aid)["id"]
        response = client.post(f"{API}/annotation-sets/{sid}/revisions", headers={
            **AUTH, "Content-Type": "application/json",
        }, content=b" " * 1025)
        assert response.status_code == 413, response.text
        assert response.json()["error"]["code"] == "REQUEST_TOO_LARGE"
        assert client.get(f"{API}/annotation-sets/{sid}", headers=AUTH).json()["latest_revision_id"] is None


def test_annotation_filters_current_project(tmp_path):
    from tests.support.annotation_parity import exercise_annotation_filters

    with make_client(tmp_path) as client:
        exercise_annotation_filters(client)


def test_annotation_cross_operation_races(tmp_path):
    from tests.support.annotation_parity import exercise_annotation_cross_operations
    with make_client(tmp_path) as client:
        exercise_annotation_cross_operations(client)


def test_annotation_sql_query_budget(tmp_path):
    from tests.support.annotation_parity import exercise_sql_annotation_budget
    with make_client(tmp_path) as client:
        exercise_sql_annotation_budget(client)


def test_annotation_route_security_matrix(tmp_path):
    from tests.support.annotation_parity import payload, save
    from uuid import uuid4
    with make_client(tmp_path) as client:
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
