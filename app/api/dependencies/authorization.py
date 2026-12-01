
from collections.abc import Sequence
from typing import Annotated

from fastapi import Depends, HTTPException, status

from app.api.authentication import CurrentUser
from app.security.permissions import get_allowed_access_levels


def get_current_user_permissions(
    current_user: CurrentUser,
) -> Sequence[str] | None:
    """
    Derive document permissions from the authenticated user's role.

    None represents unrestricted access for an admin.
    """

    try:
        return get_allowed_access_levels(current_user.role)

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User role has no configured permissions",
        ) from exc


def require_admin(
    current_user: CurrentUser,
):
    """Allow access only to authenticated admin users."""

    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required",
        )

    return current_user


AllowedAccessLevels = Annotated[
    Sequence[str] | None,
    Depends(get_current_user_permissions),
]
