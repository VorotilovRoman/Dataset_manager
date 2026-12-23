"""Compare real HTTP pages under a fixed SQL budget with the worker disabled."""
from fastapi.testclient import TestClient

from app.main import create_app
from app.storage.sql.job_repository import SQLJobRepository
from tests.integration.test_asset_api import API, AUTH, new_project, upload
from tests.integration.test_asset_catalog_api import distinct_png
from tests.integration.test_dataset_items import _create, _put
from tests.integration.test_dataset_publication import _command, _publish
from tests.support.annotation_parity import create_set, save
from tests.support.catalog_query_budget import capture_sql
from tests.support.stage6_jobs import proposed


def exercise_pages(settings):
    with TestClient(create_app(settings, job_handlers={})) as client:
        engine = client.app.state.storage.engine
        jobs = SQLJobRepository(engine)
        pid = new_project(client, "pages")
        assets = [upload(client, pid, distinct_png(i)).json()["asset"]["id"] for i in range(4)]
        aid = assets[0]
        did, items = _create(client, pid)
        datasets = f"{API}/projects/{pid}/datasets"
        dataset = f"{API}/datasets/{did}"
        versions = dataset + "/versions"
        rows = [{"asset_id": key, "split": "train"} for key in assets]
        assert _put(client, items, 1, rows).status_code == 200
        sid = create_set(client, pid, aid)["id"]
        base = None
        for i in range(4):
            jobs.create_job(proposed())
            result = save(client, sid, {"base_revision_id": base, "image_labels": [], "objects": []})
            assert result.status_code == 201, result.text
            base = result.json()["id"]
            if i == 3:
                break
            other = new_project(client, f"pages-{i}")
            assert client.post(f"{API}/projects/{other}/assets/{aid}", headers=AUTH, json={}).status_code == 201
            create_set(client, pid, aid, f"Set {i}")
            assert client.post(datasets, headers=AUTH, json={"name": f"Data {i}"}).status_code == 201
            assert _publish(client, items.removesuffix("/items"), _command(2 if not i else 1, True)).status_code == 200
            revision = client.get(dataset, headers=AUTH).json()["revision"]
            draft = client.post(versions, headers=AUTH, json={"expected_revision": revision})
            assert draft.status_code == 201, draft.text
            items = f"{API}/dataset-versions/{draft.json()['id']}/items"

        memberships = f"{API}/assets/{aid}/memberships"
        for url, budget in [
            (memberships, 3), (datasets, 4), (versions, 4), (items, 2),
            (f"{API}/projects/{pid}/assets/{aid}/annotation-sets", 5),
            (f"{API}/annotation-sets/{sid}/revisions", 4), (f"{API}/jobs", 4),
        ]:
            def page(limit, offset):
                with capture_sql(engine) as statements:
                    response = client.get(url, headers=AUTH, params={"limit": limit, "offset": offset})
                assert response.status_code == 200, (url, response.text)
                # Includes the endpoint readiness checks as well as the data queries.
                assert 0 < len(statements) <= budget, (url, statements)
                data = response.json()
                assert (data["total"], data["limit"], data["offset"]) == (4, limit, offset)
                if url == items:
                    assert data["revision"] == 1 and "LIMIT" in statements[-1].upper()
                return data["items"]

            full = page(4, 0)
            assert len(full) == 4
            assert page(1, 0) + page(3, 1) == full
            assert page(1, 4) == []
        for params in ({"limit": 0}, {"limit": 101}, {"offset": -1}):
            assert client.get(memberships, headers=AUTH, params=params).status_code == 422
