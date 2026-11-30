from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.dependencies.authorization import (
    get_current_user_permissions,
)


def test_public_user_permissions():
    user = SimpleNamespace(role="public")

    result = get_current_user_permissions(user)

    assert result == ("public",)


def test_hr_user_permissions():
    user = SimpleNamespace(role="hr")

    result = get_current_user_permissions(user)

    assert result == ("public", "hr")


def test_admin_user_permissions():
    user = SimpleNamespace(role="admin")

    result = get_current_user_permissions(user)

    assert result is None


def test_unknown_role_is_forbidden():
    user = SimpleNamespace(role="unknown")

    with pytest.raises(HTTPException) as exc:
        get_current_user_permissions(user)

    assert exc.value.status_code == 403