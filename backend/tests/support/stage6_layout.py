"""Layout activation and corruption refusal, shared fake/real S3."""
from uuid import UUID, uuid4

import pytest
from botocore.exceptions import ClientError

from app.storage.s3.dataset_layout import activate_empty, key, marker, select_layout, MARKER
from app.storage.s3.dataset_v2_documents import canonical, MAX_METADATA, MAX_PAYLOAD
from app.storage.s3.dataset_v2_repository import S3DatasetV2Repository
from tests.integration.test_asset_api import API, AUTH
from tests.integration.test_dataset_publication import _unannotated, _command, _publish
from tests.support.stage6_corpus import exercise as golden


def exercise_layout(backend, factory):
    backend.initialize()
    assert select_layout(backend) is None
    active = activate_empty(backend)
    assert marker(backend) == active
    with pytest.raises(ValueError, match="already activated"):
        activate_empty(backend)
    marker_key = key(backend, MARKER)
    client, bucket = backend.client, backend.bucket

    def raw(k):
        response = client.get_object(Bucket=bucket, Key=k)
        try:
            return response["Body"].read()
        finally:
            response["Body"].close()

    def put(k, data):
        client.put_object(Bucket=bucket, Key=k, Body=data, ContentType="application/json")

    def delete(k):
        client.delete_object(Bucket=bucket, Key=k)

    def snapshot():
        result = {}
        paginator = None
        while True:
            options = {"Bucket": bucket, "Prefix": backend.prefix + "/"}
            if paginator:
                options["ContinuationToken"] = paginator
            page = client.list_objects_v2(**options)
            for item in page.get("Contents", []):
                result[item["Key"]] = raw(item["Key"])
            if not page.get("IsTruncated"):
                return result
            paginator = page["NextContinuationToken"]

    initial_marker = raw(marker_key)
    with pytest.raises(ClientError) as failure:
        client.put_object(Bucket=bucket, Key=marker_key, Body=b"must not replace",
                          IfNoneMatch="*", ContentType="application/json")
    assert failure.value.response["Error"]["Code"] in {"412", "PreconditionFailed"}
    assert raw(marker_key) == initial_marker
    golden(factory)
    with factory() as api:
        repo = api.app.state.datasets
        assert isinstance(repo, S3DatasetV2Repository)
        _, _, _, url = _unannotated(api)
        command = _command(2, True)
        result = _publish(api, url, command)
        assert result.status_code == 200, result.text
        published = result.json()
        loc = repo._locators[UUID(published["id"])]
        payload_key = repo.documents.payload_key(loc)
        locator_key = repo.documents.locator_key(loc["dataset_id"], loc["version_no"])

    def refused(message):
        before = snapshot()
        with pytest.raises(ValueError, match=message):
            with factory():
                pytest.fail("invalid layout/graph opened")
        assert snapshot() == before

    delete(marker_key)
    refused("Unmarked v2")
    put(marker_key, b'{"schema_version":3}')
    refused("Unsupported dataset layout")
    put(marker_key, initial_marker)
    foreign = key(backend, "datasets-v2/" + str(uuid4()) + "/heads/stray.json")
    put(foreign, b"{}")
    refused("Foreign v2")
    delete(foreign)
    legacy = key(backend, "records/datasets/stray.json")
    put(legacy, b"{}")
    refused("explicit upgrade")
    delete(legacy)
    original = raw(payload_key)
    put(payload_key, b"{}")
    refused("length/hash")
    put(payload_key, original)
    original = raw(locator_key)
    delete(locator_key)
    refused("version count mismatch")
    put(locator_key, original)
    with factory() as api:
        assert api.get(url, headers=AUTH).json() == published
        assert _publish(api, url, command).json() == published
    print("STAGE6 B3 LAYOUT PASS - conditional marker, fail-closed startup, corruption restore, golden and retry", flush=True)
