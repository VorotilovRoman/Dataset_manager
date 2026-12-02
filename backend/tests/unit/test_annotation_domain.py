"""Pure Stage 4 domain tests; no database or API dependency."""
from uuid import uuid4

import pytest

from app.domain.annotations import (
    AnnotationError, AppendRevision, CreateAnnotationSet, Geometry, ImageLabel,
    ObjectAnnotation, annotation_state, validate_revision,
)
from app.domain.catalog import ClassRecord


@pytest.mark.parametrize("values", [
    (-1, 0, 1, 1), (0, -1, 1, 1), (0, 0, 0, 1), (0, 0, 1, -1),
    (float("nan"), 0, 1, 1), (float("inf"), 0, 1, 1),
    (0, 0, float("-inf"), 1), (True, 0, 1, 1), ("1", 0, 1, 1),
    (None, 0, 1, 1), (10**1000, 0, 1, 1),
])
def test_invalid_geometry(values):
    with pytest.raises(AnnotationError) as exc:
        Geometry(*values)
    assert exc.value.status == 422


def test_geometry_original_edges_and_fractional_coordinates():
    Geometry(0, 0, 640, 480).validate_bounds(640, 480)
    value = Geometry(639.25, 479.5, .75, .5)
    value.validate_bounds(640, 480)
    assert value.x == 639.25
    with pytest.raises(AnnotationError):
        Geometry(639.25, 479.5, .76, .5).validate_bounds(640, 480)
    with pytest.raises(AnnotationError):
        Geometry(639.25, 479.5, .75, .51).validate_bounds(640, 480)


@pytest.mark.parametrize("task,kind,objects,allowed", [
    ("classification", "image", False, True),
    ("classification", "object", False, False),
    ("classification", "both", True, False),
    ("detection", "object", True, True),
    ("detection", "image", True, False),
    ("detection", "both", False, False),
    ("mixed", "both", True, True),
    ("mixed", "both", False, True),
])
def test_task_and_class_scope(task, kind, objects, allowed):
    pid, cid = uuid4(), uuid4()
    cls = ClassRecord(cid, pid, "A", "Class", "#112233", kind, True, 3)
    command = AppendRevision(None, () if objects else (ImageLabel(cid),),
                             (ObjectAnnotation(uuid4(), cid, Geometry(0, 0, 1, 1)),) if objects else ())
    kwargs = dict(project_id=pid, task_kind=task, width=12, height=9, classes={cid: cls})
    if allowed:
        assert validate_revision(command, **kwargs)[0].class_revision == 3
    else:
        with pytest.raises(AnnotationError):
            validate_revision(command, **kwargs)


def test_duplicates_empty_and_normalization():
    cid = uuid4()
    with pytest.raises(AnnotationError, match="Duplicate"):
        AppendRevision(None, (ImageLabel(cid), ImageLabel(cid)), ())
    obj = ObjectAnnotation(uuid4(), cid, Geometry(0, 0, 1, 1))
    with pytest.raises(AnnotationError, match="Duplicate"):
        AppendRevision(None, (), (obj, obj))
    assert CreateAnnotationSet(uuid4(), uuid4(), "  Ａ  ", "mixed").name == "A"
    with pytest.raises(AnnotationError):
        CreateAnnotationSet(uuid4(), uuid4(), "a\x00", "mixed")
    assert annotation_state(None, 0, 0) == "unstarted"
    assert annotation_state(1, 0, 0) == "empty"
    assert annotation_state(2, 1, 0) == "annotated"


def test_annotation_exact_maximum_cardinality():
    from app.domain.annotations import MAX_LABELS, MAX_OBJECTS
    pid = uuid4()
    classes = {cid: ClassRecord(cid, pid, str(i), str(i), "#112233", "both", True, 1)
               for i, cid in enumerate(uuid4() for _ in range(MAX_LABELS))}
    labels = tuple(ImageLabel(cid) for cid in classes)
    objects = tuple(ObjectAnnotation(uuid4(), labels[0].class_id, Geometry(0, 0, 1, 1))
                    for _ in range(MAX_OBJECTS))
    command = AppendRevision(None, labels, objects)
    assert len(validate_revision(command, project_id=pid, task_kind="mixed",
                                 width=12, height=9, classes=classes)) == MAX_LABELS
    with pytest.raises(AnnotationError):
        AppendRevision(None, labels + (ImageLabel(uuid4()),), ())
    with pytest.raises(AnnotationError):
        AppendRevision(None, (), objects + (ObjectAnnotation(uuid4(), labels[0].class_id, Geometry(0, 0, 1, 1)),))
