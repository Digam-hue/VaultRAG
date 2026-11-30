from collections.abc import Sequence


ROLE_ACCESS_LEVELS: dict[str, tuple[str, ...] | None] = {
    "public": ("public",),
    "hr": ("public", "hr"),
    "admin": None,
}


def get_allowed_access_levels(
    role: str,
) -> Sequence[str] | None:
    """
    Return document access levels permitted for a user role.

    None means unrestricted access (admin).
    """

    if role not in ROLE_ACCESS_LEVELS:
        raise ValueError(f"Unknown user role: {role}")

    return ROLE_ACCESS_LEVELS[role]


def has_access(
    role: str,
    access_level: str,
) -> bool:
    """Check whether a role can access a document level."""

    allowed_levels = get_allowed_access_levels(role)

    if allowed_levels is None:
        return True

    return access_level in allowed_levels


ROLE_INGESTION_ACCESS_LEVELS: dict[str, tuple[str, ...]] = {
    "public": (),
    "hr": ("hr",),
    "admin": ("public", "hr"),
}


def can_index_document(role: str, access_level: str) -> bool:
    if role not in ROLE_INGESTION_ACCESS_LEVELS:
        return False

    return access_level in ROLE_INGESTION_ACCESS_LEVELS[role]