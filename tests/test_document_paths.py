
from pathlib import Path

import pytest

from app.core.document_paths import (
    validate_document_source,
    resolve_document_path,
)


@pytest.mark.parametrize(
    "source",
    [
        "HR/policy.txt",
        "Finance/policy.txt",
        "Public/company_policy.txt",
    ],
)
def test_valid_relative_sources(source):
    assert validate_document_source(source) == source


@pytest.mark.parametrize(
    "source",
    [
        "",
        "../secret.txt",
        "../../.env",
        "HR/../secret.txt",
        "/etc/passwd",
        "HR\\policy.txt",
        "HR//policy.txt",
        "./policy.txt",
    ],
)
def test_invalid_relative_sources(source):
    with pytest.raises(ValueError):
        validate_document_source(source)


def test_resolve_document_path_inside_documents_directory(tmp_path):
    documents_dir = tmp_path / "documents"
    documents_dir.mkdir()

    hr_dir = documents_dir / "HR"
    hr_dir.mkdir()

    file_path = hr_dir / "policy.txt"
    file_path.write_text("HR policy")

    result = resolve_document_path(
        documents_dir,
        "HR/policy.txt",
    )

    assert result == file_path.resolve()


def test_resolve_document_path_rejects_traversal(tmp_path):
    documents_dir = tmp_path / "documents"
    documents_dir.mkdir()

    with pytest.raises(ValueError):
        resolve_document_path(
            documents_dir,
            "../../secret.txt",
        )


def test_resolve_document_path_rejects_symlink_escape(tmp_path):
    documents_dir = tmp_path / "documents"
    documents_dir.mkdir()

    outside_file = tmp_path / "secret.txt"
    outside_file.write_text("secret")

    link = documents_dir / "secret-link.txt"
    link.symlink_to(outside_file)

    with pytest.raises(ValueError):
        resolve_document_path(
            documents_dir,
            "secret-link.txt",
        )
