import pytest

from app.security.permissions import (
    get_allowed_access_levels,
    has_access,
)


def test_public_permissions():
    assert get_allowed_access_levels("public") == ("public",)


def test_hr_permissions():
    assert get_allowed_access_levels("hr") == ("public", "hr")


def test_admin_permissions():
    assert get_allowed_access_levels("admin") is None


def test_public_cannot_access_hr():
    assert has_access("public", "hr") is False


def test_hr_can_access_public():
    assert has_access("hr", "public") is True


def test_hr_can_access_hr():
    assert has_access("hr", "hr") is True


def test_admin_can_access_any_level():
    assert has_access("admin", "hr") is True
    assert has_access("admin", "public") is True
    assert has_access("admin", "future_level") is True


def test_unknown_role_is_rejected():
    with pytest.raises(ValueError):
        get_allowed_access_levels("unknown")


from app.security.permissions import (
    can_index_document,
    is_document_allowed,
)


def test_unknown_access_level_blocked_for_public():
    assert has_access("public", "manager") is False


def test_missing_access_level_blocked():
    assert has_access("public", "") is False


def test_unknown_role_cannot_index():
    assert can_index_document("unknown", "public") is False


def test_public_cannot_index():
    assert can_index_document("public", "public") is False


def test_hr_can_index_hr_documents():
    assert can_index_document("hr", "hr") is True


def test_hr_cannot_index_public_documents():
    assert can_index_document("hr", "public") is False


def test_admin_can_index_public_and_hr():
    assert can_index_document("admin", "public") is True
    assert can_index_document("admin", "hr") is True


def test_missing_document_metadata_is_rejected():
    assert is_document_allowed({}, ["public"]) is False


def test_empty_permission_list_rejects_every_document():
    assert is_document_allowed(
        {"access_level": "public"},
        [],
    ) is False
