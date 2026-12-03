"""Exact metadata statistics over pinned items, independent of live catalog."""
from collections import Counter
from uuid import UUID

from app.domain.datasets import DatasetError, SPLITS, bounded_items

SPLIT_KEYS = (*SPLITS, "unassigned")


def unavailable():
    return DatasetError(503, "DATASET_STORAGE_UNAVAILABLE", "Dataset statistics references are inconsistent")


def revision_counts(revision):
    return (dict(Counter(str(i.class_id) for i in revision.image_labels)),
            dict(Counter(str(i.class_id) for i in revision.objects)))


def _counts():
    return dict(images=0, unstarted=0, empty=0, annotated=0, image_labels=0,
                bboxes=0, original_bytes=0)


def _class_counts():
    return dict(images=0, image_labels=0, bboxes=0)


def dataset_statistics(version, items, resolve):
    """resolve(item) -> (original byte_size, label_counts, bbox_counts).

    Membership and latest pointers deliberately do not participate. Missing
    historical facts are errors, not zeros. Each image counts once per class
    even if it has both image labels and several objects of that class.
    """
    items = bounded_items(items)
    total = _counts()
    splits = {key: _counts() for key in SPLIT_KEYS}
    classes = {}
    for item in items:
        size, labels, objects = resolve(item)
        if type(size) is not int or size <= 0:
            raise unavailable()
        ids = set(labels) | set(objects)
        if item.annotation_revision_id is None and ids:
            raise unavailable()
        state = ("unstarted" if item.annotation_revision_id is None else
                 "annotated" if ids else "empty")
        for group in (total, splits[item.split]):
            group["images"] += 1
            group[state] += 1
            group["original_bytes"] += size
            group["image_labels"] += sum(labels.values())
            group["bboxes"] += sum(objects.values())
        for cid in sorted(ids):
            try:
                if str(UUID(cid)) != cid:
                    raise ValueError("Noncanonical class UUID")
            except (ValueError, TypeError, AttributeError) as exc:
                raise unavailable() from exc
            nlabels, nobjects = labels.get(cid, 0), objects.get(cid, 0)
            if type(nlabels) is not int or nlabels not in (0, 1) or type(nobjects) is not int or nobjects < 0 or not (nlabels or nobjects):
                raise unavailable()
            entry = classes.setdefault(cid, {"class_id": cid, **_class_counts(),
                       "splits": {key: _class_counts() for key in SPLIT_KEYS}})
            for group in (entry, entry["splits"][item.split]):
                group["images"] += 1
                group["image_labels"] += nlabels
                group["bboxes"] += nobjects
    if version.state == "published" and set(classes) != {c["id"] for c in version.classes_snapshot}:
        raise unavailable()
    return {"version_id": str(version.id), "revision": version.revision, "state": version.state,
            "totals": total, "splits": splits, "classes": [classes[c] for c in sorted(classes)]}
