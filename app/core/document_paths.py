
from pathlib import Path, PurePosixPath


def validate_document_source(source: str) -> str:
    """
    Validate and normalize a document's relative POSIX path.

    Examples:
        HR/policy.txt -> accepted
        Finance/policy.txt -> accepted
        ../secret.txt -> rejected
        /etc/passwd -> rejected
        HR\\policy.txt -> rejected
    """

    if not isinstance(source, str) or not source:
        raise ValueError("Document source cannot be empty")

    if source != source.strip():
        raise ValueError("Document source cannot contain surrounding whitespace")

    if "\x00" in source:
        raise ValueError("Document source contains an invalid character")

    # We store source paths in Chroma using POSIX separators.
    if "\\" in source:
        raise ValueError("Use forward slashes in document paths")

    relative_path = PurePosixPath(source)

    if relative_path.is_absolute():
        raise ValueError("Absolute paths are not allowed")

    if any(part in {"", ".", ".."} for part in source.split("/")):
        raise ValueError("Invalid relative document path")

    if relative_path.as_posix() != source:
        raise ValueError("Document source must be a normalized relative path")

    return source


def resolve_document_path(documents_dir: Path, source: str) -> Path:
    """
    Resolve a relative source inside DOCUMENTS_DIR.
    Also protects against symlinks escaping the documents directory.
    """

    source = validate_document_source(source)

    root = documents_dir.resolve()
    file_path = (root / source).resolve()

    if not file_path.is_relative_to(root):
        raise ValueError("Document must be inside the documents directory")

    return file_path
