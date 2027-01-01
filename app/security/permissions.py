
from collections.abc import Mapping, Sequence
from typing import Any


ROLE_ACCESS_LEVELS: dict[str, tuple[str, ...] | None] = {
    "public": ("public",),
    "hr": ("public", "hr"),
    "admin": None,
}


ROLE_INGESTION_ACCESS_LEVELS: dict[str, tuple[str, ...]] = {
    "public": (),
    "hr": ("hr",),
    "admin": ("public", "hr"),
}


def get_allowed_access_levels(
    role: str,
) -> Sequence[str] | None:
    """
    Return access levels permitted for a role.

    None means unrestricted access for an authenticated admin.
    An empty sequence means no access.
    """

    if role not in ROLE_ACCESS_LEVELS:
        raise ValueError(f"Unknown user role: {role}")

    return ROLE_ACCESS_LEVELS[role]


def has_access(
    role: str,
    access_level: str,
) -> bool:
    """Check whether a role can access a document level."""

    if not isinstance(access_level, str) or not access_level.strip():
        return False

    allowed_levels = get_allowed_access_levels(role)

    if allowed_levels is None:
        return True

    return access_level in allowed_levels


def can_index_document(
    role: str,
    access_level: str,
) -> bool:
    """Check whether a role can index a document at a given level."""

    if role not in ROLE_INGESTION_ACCESS_LEVELS:
        return False

    if not isinstance(access_level, str):
        return False

    return access_level in ROLE_INGESTION_ACCESS_LEVELS[role]


def is_document_allowed(
    metadata: Mapping[str, Any] | None,
    allowed_access_levels: Sequence[str] | None,
) -> bool:
    """
    Defensively validate document access metadata.

    None:
        Authenticated admin has unrestricted access.

    Empty sequence:
        No documents are allowed.

    Non-empty sequence:
        Document must have an access_level included in the
        explicitly allowed levels.

    Missing or malformed access metadata always fails closed.
    """

    if not isinstance(metadata, Mapping):
        return False

    access_level = metadata.get("access_level")

    if not isinstance(access_level, str) or not access_level.strip():
        return False

    if allowed_access_levels is None:
        return True

    return access_level in allowed_access_levels
