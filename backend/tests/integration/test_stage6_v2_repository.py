"""Candidate-only HTTP integration using isolated fake S3."""
from uuid import UUID

import pytest

from tests.contract.test_s3_storage import MemoryS3Client
from tests.integration.test_s3_asset_api import s3_client
from tests.integration.test_asset_api import API, AUTH, new_project
from tests.integration.test_dataset_publication import _unannotated
from tests.support.stage6_v2_repository import (
    select_candidate, exercise_parity, exercise_history_io, exercise_recovery,
)


def candidate(monkeypatch):
    fake = MemoryS3Client()
    select_candidate(monkeypatch)
    return fake, lambda: s3_client(monkeypatch, fake)


def test_v2_rest_parity(monkeypatch):
    _, factory = candidate(monkeypatch)
    exercise_parity(factory)


def test_v2_history_io(monkeypatch):
    _, factory = candidate(monkeypatch)
    exercise_history_io(factory, monkeypatch)


def test_v2_rest_recovery(monkeypatch):
    _, factory = candidate(monkeypatch)
    exercise_recovery(factory, monkeypatch)


def test_v2_rejects_corrupt_payload(monkeypatch):
    fake, factory = candidate(monkeypatch)
    with factory() as client:
        _, _, _, url = _unannotated(client)
        repo = client.app.state.datasets
        loc = repo._locators[UUID(url.rsplit("/", 1)[-1])]
        key = repo.documents.payload_key(loc)
        original = fake.objects[key]
    fake.objects[key] = b"{}"
    snapshot = dict(fake.objects)
    with pytest.raises(ValueError, match="length/hash"):
        with factory():
            pytest.fail("corrupt graph opened")
    assert fake.objects == snapshot
    fake.objects[key] = original
    with factory() as client:
        assert client.get(url, headers=AUTH).status_code == 200


def test_v2_refuses_legacy_without_upgrade(monkeypatch):
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        _unannotated(client)
    snapshot = dict(fake.objects)
    select_candidate(monkeypatch)
    with pytest.raises(ValueError, match="explicit upgrade"):
        with s3_client(monkeypatch, fake):
            pytest.fail("legacy graph opened")
    assert fake.objects == snapshot
