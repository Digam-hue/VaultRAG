
from app.ingestion.document_builder import create_documents


def test_create_documents_preserves_relative_source():
    chunks = [
        "Employee Leave Policy",
        "Employees receive 18 days.",
    ]

    documents = create_documents(
        chunks=chunks,
        source="HR/leave_policy.txt",
        document_id="doc-123",
        content_hash="hash-123",
    )

    assert len(documents) == 2

    assert documents[0].page_content == "Employee Leave Policy"
    assert documents[0].metadata["source"] == "HR/leave_policy.txt"
    assert documents[0].metadata["chunk_id"] == 0

    assert documents[1].metadata["source"] == "HR/leave_policy.txt"
    assert documents[1].metadata["chunk_id"] == 1


def test_same_filename_in_different_folders_has_distinct_sources():
    hr_documents = create_documents(
        chunks=["HR policy content"],
        source="HR/monthly_report.txt",
        document_id="hr-document-id",
        content_hash="hr-hash",
    )

    finance_documents = create_documents(
        chunks=["Finance report content"],
        source="Finance/monthly_report.txt",
        document_id="finance-document-id",
        content_hash="finance-hash",
    )

    assert (
        hr_documents[0].metadata["source"]
        != finance_documents[0].metadata["source"]
    )

    assert (
        hr_documents[0].metadata["document_id"]
        != finance_documents[0].metadata["document_id"]
    )


def test_empty_chunks_are_skipped():
    chunks = [
        "First chunk",
        "",
        "   ",
        "Second chunk",
    ]

    documents = create_documents(
        chunks=chunks,
        source="HR/test.txt",
        document_id="doc-123",
        content_hash="hash-123",
    )

    assert len(documents) == 2
    assert documents[0].metadata["chunk_id"] == 0
    assert documents[1].metadata["chunk_id"] == 1
    assert documents[0].metadata["chunk_count"] == 2
