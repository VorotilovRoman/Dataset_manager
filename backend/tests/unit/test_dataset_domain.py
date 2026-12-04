"""Stage 5 pure domain split contracts."""
from collections import Counter
from uuid import UUID

import pytest

from app.domain.datasets import (
    DatasetError, DraftItem, SplitSpec, assign_split, canonical_items,
)


@pytest.mark.parametrize("args", [
    (70, 20, 9, 42), (70, 20, 11, 42), (-1, 1, 100, 42),
    (True, 49, 50, 42), (70.0, 20, 10, 42),
    (70, 20, 10, True), (70, 20, 10, 2**63),
    (70, 20, 10, -(2**63)-1),
])
def test_invalid_split(args):
    with pytest.raises(DatasetError) as exc:
        SplitSpec(*args)
    assert exc.value.status == 422


@pytest.mark.parametrize("count,ratios,expected", [
    (0, (70, 20, 10), (0, 0, 0)),
    (1, (50, 50, 0), (1, 0, 0)),
    (3, (34, 33, 33), (1, 1, 1)),
    (7, (70, 20, 10), (5, 1, 1)),
    (17, (0, 0, 100), (0, 0, 17)),
    (1000, (70, 20, 10), (700, 200, 100)),
])
def test_quotas(count, ratios, expected):
    assert SplitSpec(*ratios, 42).quotas(count) == expected


def test_assignment_reproducibility_and_pinned_revisions():
    items = [DraftItem(UUID(int=i), UUID(int=i+100)) for i in range(1, 101)]
    spec = SplitSpec(70, 20, 10, 42)
    result = assign_split(items, spec)
    assert result == assign_split(reversed(items), spec)
    assert result == assign_split(result, spec)
    assert result != assign_split(items, SplitSpec(70, 20, 10, 43))
    assert Counter(i.split for i in result) == {"train": 70, "val": 20, "test": 10}
    assert [i.annotation_revision_id for i in result] == [i.annotation_revision_id for i in items]
    assert assign_split([], spec) == ()


def test_duplicate_asset_rejected_even_with_different_split():
    uid = UUID(int=1)
    with pytest.raises(DatasetError, match="more than once"):
        canonical_items([DraftItem(uid, split="train"), DraftItem(uid, split="val")])


def test_invalid_item():
    with pytest.raises(DatasetError):
        DraftItem(UUID(int=1), split="invalid")
    with pytest.raises(DatasetError):
        DraftItem("not-a-uuid")


def test_split_golden_vector():
    items = [DraftItem(UUID(int=i)) for i in range(1, 11)]
    assert [i.split for i in assign_split(items, SplitSpec(70, 20, 10, 42))] == [
        "train", "test", "train", "train", "train", "train", "val", "val", "train", "train"]


@pytest.mark.parametrize("seed", [-2**63, 0, 2**63-1])
def test_seed_wire_roundtrip(seed):
    from app.domain.datasets import parse_split_seed, split_provenance, read_split_provenance
    assert parse_split_seed(str(seed)) == parse_split_seed(seed) == seed
    spec = SplitSpec(70, 20, 10, seed)
    assert read_split_provenance(split_provenance(spec)) == spec


@pytest.mark.parametrize("seed", [True, 1.0, "01", "+1", "-0", " 1", "1e1", "١", str(2**63), str(-2**63-1)])
def test_invalid_seed_wire(seed):
    from app.domain.datasets import parse_split_seed
    with pytest.raises(DatasetError):
        parse_split_seed(seed)
