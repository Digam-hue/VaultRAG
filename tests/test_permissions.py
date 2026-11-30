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