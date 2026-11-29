"""Stage 2.0: catalog value normalization, DTOs and optimistic lock headers."""
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.api.v1.schemas.catalog import (
    ClassCreate,
    ClassPatch,
    DomainCreate,
    DomainPatch,
    Page,
    PageParams,
    ProjectCreate,
    ProjectPatch,
    ProjectRead,
)
from app.domain.catalog import (
    CatalogError,
    entity_tag,
    normalize_code,
    normalize_color,
    normalize_name,
    normalize_search,
    normalize_slug,
    parse_entity_tag,
)


def test_domain_create_normalizes_names_slug_and_description():
    obj = DomainCreate.model_validate({
        "slug": "  WELD-INSPECTION  ",
        "name": "  Сварные соединения  ",
        "description": "  Контроль  ",
        "parent_id": None,
    })
    assert obj.slug == "weld-inspection"
    assert obj.name == "Сварные соединения"
    assert obj.description == "Контроль"
    assert obj.parent_id is None


@pytest.mark.parametrize(
    "value",
    ["", " ", "а-я", "hello_world", "-invalid", "invalid-", "two--hyphens", "dots.com", "x" * 201],
)
def test_slug_is_rejected_when_invalid(value):
    with pytest.raises((ValueError, ValidationError)):
        ProjectCreate(name="Valid", slug=value)


@pytest.mark.parametrize("value", ["", "   ", "x" * 201])
def test_name_is_required_after_trim(value):
    with pytest.raises(ValidationError):
        DomainCreate(name=value, slug="valid")


def test_extra_properties_are_forbidden_and_server_fields_are_private():
    with pytest.raises(ValidationError):
        ProjectCreate(name="Valid", slug="valid", revision=55)
    with pytest.raises(ValidationError):
        ClassCreate(name="Valid", code="valid", color_hex="#112233", is_active=False)


def test_class_code_color_and_kind_validation():
    obj = ClassCreate(name=" Пора ", code="DEFECT_1", color_hex="#aabbcc", kind="object")
    assert obj.name == "Пора"
    assert obj.color_hex == "#AABBCC"
    assert obj.code == "DEFECT_1"
    for bad_code in ("", "has spaces", "cyrillic-ошибка"):
        with pytest.raises(ValidationError):
            ClassCreate(name="Valid", code=bad_code, color_hex="#000000")
    for bad_color in ("#FFF", "aabbcc", "#xyzxyz"):
        with pytest.raises(ValidationError):
            ClassCreate(name="Valid", code="ok", color_hex=bad_color)
    with pytest.raises(ValidationError):
        ClassCreate(name="Valid", code="ok", color_hex="#112233", kind="segment")


def test_patch_rejects_empty_and_null_required_fields():
    with pytest.raises(ValidationError):
        ProjectPatch.model_validate({})
    with pytest.raises(ValidationError):
        DomainPatch.model_validate({"name": None})
    with pytest.raises(ValidationError):
        ProjectPatch.model_validate({"slug": None})
    with pytest.raises(ValidationError):
        ClassPatch.model_validate({"color_hex": None})
    with pytest.raises(ValidationError):
        ClassPatch.model_validate({})
    with pytest.raises(ValidationError):
        DomainPatch.model_validate({"unexpected": True})


def test_patch_explicit_null_clears_optional_fields():
    patch = ProjectPatch.model_validate({"domain_id": None, "description": None})
    assert patch.model_dump(exclude_unset=True) == {
        "domain_id": None, "description": None,
    }
    assert "slug" not in patch.model_fields_set
    class_patch = ClassPatch.model_validate({"color_hex": "#00aaFF"})
    assert class_patch.model_dump(exclude_unset=True) == {"color_hex": "#00AAFF"}


def test_pagination_and_uuid_output():
    params = PageParams()
    assert (params.limit, params.offset, params.sort) == (20, 0, "-created_at")
    for kwargs in ({"limit": 0}, {"limit": 101}, {"offset": -1}, {"q": "x" * 201}):
        with pytest.raises(ValidationError):
            PageParams(**kwargs)
    payload = ProjectRead(
        id=UUID("81bfba75-4052-40b8-82ac-3a5ebf694366"),
        name="Test", slug="test", description=None,
        domain_id=None, revision=1,
        created_at="2026-11-19T08:00:00Z", updated_at="2026-11-19T08:00:00Z",
    )
    page = Page[ProjectRead](items=[payload], total=1, limit=20, offset=0)
    assert page.model_dump(mode="json")["items"][0]["id"] == str(payload.id)


def test_etags_and_precondition_errors():
    assert entity_tag(4) == '"rev-4"'
    assert parse_entity_tag('"rev-4"') == 4
    with pytest.raises(CatalogError) as exc:
        parse_entity_tag(None)
    assert exc.value.status == 428
    for invalid in ("4", "W/\"rev-4\"", '"rev-0"', '"rev-x"', "*"):
        with pytest.raises(CatalogError) as exc:
            parse_entity_tag(invalid)
        assert exc.value.status == 422


def test_unicode_search_and_helpers():
    assert normalize_search("  ＴＥＳＴ  ") == "test"
    assert normalize_search("  СВАРКА  ") == "сварка"
    assert normalize_name("  Проект  ") == "Проект"
    assert normalize_slug(" My-Slug ") == "my-slug"
    assert normalize_code(" Valid-Code_1 ") == "Valid-Code_1"
    assert normalize_color("#aabbcc") == "#AABBCC"
