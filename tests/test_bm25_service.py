
import pytest

from app.services.bm25_service import BM25Service


@pytest.fixture
def documents():
    return [
        {
            "page_content": (
                "Employees receive 20 days of annual leave."
            ),
            "metadata": {"source": "HR/leave_policy.txt"},
        },
        {
            "page_content": (
                "The company provides medical insurance."
            ),
            "metadata": {"source": "HR/medical_policy.txt"},
        },
        {
            "page_content": (
                "Staff members receive paid vacation days."
            ),
            "metadata": {"source": "HR/vacation_policy.txt"},
        },
    ]


def test_bm25_returns_matching_documents(documents):
    service = BM25Service()

    results = service.search(
        question="annual leave",
        documents=documents,
        top_k=3,
    )

    assert len(results) >= 1
    assert results[0]["metadata"]["source"] == "HR/leave_policy.txt"


def test_bm25_excludes_documents_without_keyword_overlap(documents):
    service = BM25Service()

    results = service.search(
        question="insurance",
        documents=documents,
        top_k=3,
    )

    assert len(results) == 1
    assert results[0]["metadata"]["source"] == "HR/medical_policy.txt"


def test_bm25_respects_top_k(documents):
    service = BM25Service()

    results = service.search(
        question="leave vacation",
        documents=documents,
        top_k=1,
    )

    assert len(results) <= 1


def test_bm25_returns_empty_for_no_matching_terms(documents):
    service = BM25Service()

    results = service.search(
        question="quantum physics",
        documents=documents,
        top_k=5,
    )

    assert results == []


def test_bm25_returns_empty_for_empty_documents():
    service = BM25Service()

    assert service.search(
        question="leave policy",
        documents=[],
    ) == []


def test_bm25_rejects_blank_question(documents):
    service = BM25Service()

    with pytest.raises(ValueError, match="Question cannot be empty"):
        service.search("   ", documents)


def test_bm25_rejects_invalid_top_k(documents):
    service = BM25Service()

    with pytest.raises(ValueError, match="top_k"):
        service.search("leave", documents, top_k=0)


def test_bm25_handles_empty_chunk_text():
    service = BM25Service()

    documents = [
        {
            "page_content": "   ",
            "metadata": {"source": "empty.txt"},
        }
    ]

    assert service.search("leave", documents) == []
