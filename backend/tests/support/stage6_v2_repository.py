"""Shared REST candidate contract and actual provider recovery.

Only tests explicitly replace the Stage5 repository constructor. No settings
flag, production selector, or migration command is introduced in B.2.
"""
from uuid import UUID, uuid4

from tests.integration.test_asset_api import API, AUTH, assert_error
from tests.integration.test_dataset_api import exercise_catalog, exercise_races
from tests.integration.test_dataset_items import exercise_items
from tests.integration.test_dataset_split import exercise_split
from tests.integration.test_dataset_validation import exercise_validation
from tests.integration.test_dataset_publication import exercise_publication, _unannotated, _publish, _command
from tests.integration.test_dataset_statistics import exercise_statistics
from tests.integration.test_dataset_closeout import exercise_body_boundary, exercise_cross_races
from tests.integration.test_dataset_final_security import exercise_security
from tests.support.stage6_corpus import exercise as exercise_golden
from app.storage.s3.dataset_v2_documents import MAX_PAYLOAD, MAX_METADATA, MAX_INTENT
from app.storage.s3.dataset_v2_repository import S3DatasetV2Repository, CACHE_BYTES


def select_candidate(monkeypatch):
    from app.storage.s3 import dataset_repository
    generation = str(uuid4())
    def construct(backend, catalog, annotations):
        return S3DatasetV2Repository(backend, catalog, annotations, generation=generation)
    monkeypatch.setattr(dataset_repository, "S3DatasetRepository", construct)
    return generation


def get(client, url):
    response = client.get(url, headers=AUTH)
    assert response.status_code == 200, response.text
    return response.json()


def exercise_parity(factory):
    exercise_golden(factory)
    with factory() as client:
        repo = client.app.state.datasets
        assert isinstance(repo, S3DatasetV2Repository)
        durl, version = exercise_catalog(client)
        exercise_races(client, sql_rollback=False)
        items_url, items = exercise_items(client)
        split_url, split = exercise_split(client)
        validate_url, report = exercise_validation(client)
        pub_url, published, pub_items = exercise_publication(client)
        stats_url, stats = exercise_statistics(client)
        exercise_security(client)
        exercise_body_boundary(client)
        exercise_cross_races(client)
        snapshots = {durl + "/versions": get(client, durl + "/versions"),
                     items_url: items, split_url: split, pub_url: published,
                     pub_url + "/items": pub_items, stats_url + "/stats": stats}
        assert repo._cache_bytes <= CACHE_BYTES
        assert not repo._keys("records/datasets/") and not repo._keys("system/datasets/transactions/")
        assert not repo.documents.pending()
    with factory() as client:
        for url, expected in snapshots.items():
            assert get(client, url) == expected
        valid = client.post(validate_url + "/validate", headers=AUTH,
                            json={"expected_revision": report["revision"]})
        assert valid.status_code == 200 and valid.json() == report
        assert get(client, durl + "/versions")["items"] == [version]
        assert not client.app.state.datasets.documents.pending()
    print("STAGE6 B2 REST PARITY PASS - golden, catalog, items, split, validation, publication, stats, security, 4MiB and races", flush=True)


def exercise_history_io(factory, monkeypatch):
    with factory() as client:
        _, _, did, url = _unannotated(client)
        parent = f"{API}/datasets/{did}"
        response = _publish(client, url, _command(2, True))
        assert response.status_code == 200, response.text
        first = response.json()
        repo = client.app.state.datasets
        docs = repo.documents
        loc = repo._locators[UUID(first["id"])]
        frozen_key = docs.payload_key(loc)
        frozen = docs._raw(frozen_key, MAX_PAYLOAD)
        for number in (2, 3, 4):
            # Once v2 exists, no subsequent mutation may read or rewrite v1 payload.
            with monkeypatch.context() as patch:
                old_get, old_put = docs.client.get_object, docs.client.put_object
                def checked_get(**kwargs):
                    assert number == 2 or kwargs["Key"] != frozen_key, "Whole-history read"
                    return old_get(**kwargs)
                def checked_put(**kwargs):
                    assert kwargs["Key"] != frozen_key, "Immutable publication rewritten"
                    return old_put(**kwargs)
                patch.setattr(docs.client, "get_object", checked_get)
                patch.setattr(docs.client, "put_object", checked_put)
                result = client.post(parent + "/versions", headers=AUTH,
                                     json={"expected_revision": get(client, parent)["revision"]})
                assert result.status_code == 201, result.text
                vid = result.json()["id"]
                result = _publish(client, f"{API}/dataset-versions/{vid}", _command(1, True))
                assert result.status_code == 200, result.text
            assert docs._raw(frozen_key, MAX_PAYLOAD) == frozen
        all_versions = get(client, parent + "/versions")
        assert all_versions["total"] == 4
        assert [v["version_no"] for v in all_versions["items"]] == [4, 3, 2, 1]
        assert get(client, parent + "/versions?limit=2&offset=1")["items"] == all_versions["items"][1:3]
        assert get(client, parent + "/versions?offset=100")["items"] == []
        assert get(client, url) == first
        assert repo._rows[UUID(did)]["version_count"] == 4
        assert "versions" not in repo._rows[UUID(did)]
        assert repo._cache_bytes <= CACHE_BYTES
    with factory() as client:
        assert get(client, parent + "/versions") == all_versions
        assert get(client, url) == first
    print("STAGE6 B2 HISTORY IO PASS - four real publications, no old payload writes/reads on later mutation", flush=True)


def exercise_recovery(factory, monkeypatch):
    for after in (False, True):
        with factory() as client:
            _, _, did, url = _unannotated(client)
            command = _command(2, True)
            repo = client.app.state.datasets
            docs = repo.documents
            head_key = docs.head_key(did)
            put = docs.client.put_object
            hits = []
            def fail(**kwargs):
                if kwargs["Key"] == head_key:
                    hits.append(head_key)
                    if after:
                        put(**kwargs)
                    raise OSError("injected head SDK failure")
                return put(**kwargs)
            with monkeypatch.context() as patch:
                patch.setattr(docs.client, "put_object", fail)
                assert_error(_publish(client, url, command), 503, "DATASET_WRITE_UNCERTAIN")
            assert len(hits) == 1 and repo._dirty and docs.dirty
            assert len(docs.pending()) == 1
            assert client.get(url, headers=AUTH).status_code == 503
        with factory() as client:
            repo = client.app.state.datasets
            assert not repo.documents.pending()
            actual = get(client, url)
            assert actual["state"] == "published" and actual["revision"] == 3
            assert actual["publication"]["operation_id"] == command["operation_id"]
            assert _publish(client, url, command).json() == actual
            vid = actual["id"]
            audits = [repo._read(k) for k in repo._keys("records/audit/")]
            assert len([a for a in audits if a["entity_id"] == vid and a["action"] == "publish"]) == 1
        print(f"STAGE6 B2 REST RECOVERY PASS head after={after}", flush=True)
