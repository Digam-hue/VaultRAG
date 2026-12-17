
from app.ingestion.document_builder import create_documents


def test_create_documents_preserves_common_metadata():
    chunks = [
        ("Employee Leave Policy", {"section_index": 0}),
        ("Employees receive 18 days.", {"section_index": 1}),
    ]

    documents = create_documents(
        chunks=chunks,
        source="HR/leave_policy.txt",
        document_id="doc-123",
        content_hash="hash-123",
        file_type="txt",
    )

    assert len(documents) == 2

    assert documents[0].metadata["source"] == "HR/leave_policy.txt"
    assert documents[0].metadata["file_type"] == "txt"
    assert documents[0].metadata["chunk_id"] == 0
    assert documents[1].metadata["chunk_id"] == 1
    assert documents[0].metadata["chunk_count"] == 2


def test_create_documents_preserves_page_metadata():
    chunks = [
        (
            "Annual leave is 18 days.",
            {
                "page_number": 4,
                "content_type": "page_text",
                "section_index": 3,
            },
        )
    ]

    documents = create_documents(
        chunks=chunks,
        source="HR/policy.pdf",
        document_id="doc-123",
        content_hash="hash-123",
        file_type="pdf",
    )

    metadata = documents[0].metadata

    assert metadata["page_number"] == 4
    assert metadata["content_type"] == "page_text"
    assert metadata["section_index"] == 3
    assert metadata["file_type"] == "pdf"


def test_create_documents_preserves_slide_metadata():
    chunks = [
        (
            "Quarterly revenue target is 300 lakh.",
            {
                "slide_number": 5,
                "content_type": "slide_text",
                "section_index": 8,
            },
        )
    ]

    documents = create_documents(
        chunks=chunks,
        source="Finance/results.pptx",
        document_id="doc-456",
        content_hash="hash-456",
        file_type="pptx",
    )

    metadata = documents[0].metadata

    assert metadata["slide_number"] == 5
    assert metadata["file_type"] == "pptx"


def test_same_filename_in_different_folders_has_distinct_sources():
    hr_documents = create_documents(
        chunks=[("HR policy", {})],
        source="HR/monthly_report.txt",
        document_id="hr-id",
        content_hash="hr-hash",
        file_type="txt",
    )

    finance_documents = create_documents(
        chunks=[("Finance report", {})],
        source="Finance/monthly_report.txt",
        document_id="finance-id",
        content_hash="finance-hash",
        file_type="txt",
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
        ("First chunk", {"section_index": 0}),
        ("", {"section_index": 1}),
        ("   ", {"section_index": 2}),
        ("Second chunk", {"section_index": 3}),
    ]

    documents = create_documents(
        chunks=chunks,
        source="HR/test.txt",
        document_id="doc-123",
        content_hash="hash-123",
        file_type="txt",
    )

    assert len(documents) == 2
    assert documents[0].metadata["chunk_id"] == 0
    assert documents[1].metadata["chunk_id"] == 1
    assert documents[0].metadata["chunk_count"] == 2
