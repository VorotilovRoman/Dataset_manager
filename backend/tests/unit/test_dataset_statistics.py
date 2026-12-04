"""Provider-neutral 1,000-item count fixture (not a provider load benchmark)."""
from datetime import datetime, timezone
from uuid import UUID

import pytest

from app.domain.datasets import DatasetError, DraftItem, DatasetVersionRecord
from app.domain.dataset_statistics import dataset_statistics


def test_thousand_item_statistics_exact():
    now = datetime.now(timezone.utc)
    version = DatasetVersionRecord(UUID(int=1), UUID(int=2), 1, "draft", 3, now, None)
    cid = str(UUID(int=10001))
    items = [DraftItem(UUID(int=i+1), UUID(int=i+1001), "train" if i < 700 else
                      "val" if i < 900 else "test") for i in range(1000)]
    stats = dataset_statistics(version, reversed(items), lambda _: (128, {cid: 1}, {cid: 2}))
    assert stats["totals"] == {"images": 1000, "annotated": 1000, "empty": 0, "unstarted": 0,
                               "image_labels": 1000, "bboxes": 2000, "original_bytes": 128000}
    assert stats["classes"][0]["images"] == 1000
    assert stats["classes"][0]["bboxes"] == 2000
    assert stats["classes"][0]["splits"]["train"]["images"] == 700
    assert stats["splits"]["val"]["original_bytes"] == 25600
    assert stats["splits"]["test"]["bboxes"] == 200


@pytest.mark.parametrize("labels,objects", [
    ({"not-a-uuid": 1}, {}),
    ({str(UUID(int=5)): True}, {}),
    ({}, {str(UUID(int=5)): -1}),
])
def test_invalid_historical_counts_fail_closed(labels, objects):
    version = DatasetVersionRecord(UUID(int=1), UUID(int=2), 1, "draft", 3,
                                   datetime.now(timezone.utc), None)
    item = DraftItem(UUID(int=3), UUID(int=4), "train")
    with pytest.raises(DatasetError) as error:
        dataset_statistics(version, [item], lambda _: (128, labels, objects))
    assert error.value.status == 503
    assert error.value.code == "DATASET_STORAGE_UNAVAILABLE"
