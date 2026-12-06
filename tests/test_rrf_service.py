
import pytest

from app.services.rrf_service import RRFService


def make_chunk(chunk_id, content, **extra):
    return {
        "page_content": content,
        "metadata": {
            "document_id": "doc-1",
            "chunk_id": chunk_id,
            "source": "HR/leave_policy.txt",
        },
        **extra,
    }


def test_rrf_combines_results_from_two_methods():
    service = RRFService(k=60)

    vector_results = [
        make_chunk(1, "Chunk A", distance=0.1),
        make_chunk(2, "Chunk B", distance=0.2),
    ]

    bm25_results = [
        make_chunk(2, "Chunk B", score=3.5),
        make_chunk(3, "Chunk C", score=2.5),
    ]

    results = service.fuse({
        "vector": vector_results,
        "bm25": bm25_results,
    })

    assert len(results) == 3

    # Chunk B is found by both methods.
    chunk_b = next(
        item for item in results
        if item["metadata"]["chunk_id"] == 2
    )

    assert chunk_b["retrieval_methods"] == ["vector", "bm25"]
    assert chunk_b["retrieval_ranks"] == {
        "vector": 2,
        "bm25": 1,
    }


def test_rrf_calculates_score_correctly():
    service = RRFService(k=60)

    vector_results = [
        make_chunk(1, "Chunk A", distance=0.1),
    ]

    bm25_results = [
        make_chunk(1, "Chunk A", score=2.0),
    ]

    results = service.fuse({
        "vector": vector_results,
        "bm25": bm25_results,
    })

    expected = (1 / 61) + (1 / 61)

    assert results[0]["rrf_score"] == pytest.approx(expected)


def test_rrf_uses_rank_not_original_scores():
    service = RRFService(k=60)

    vector_results = [
        make_chunk(1, "Chunk A", distance=0.01),
        make_chunk(2, "Chunk B", distance=0.99),
    ]

    bm25_results = [
        make_chunk(2, "Chunk B", score=1000.0),
    ]

    results = service.fuse({
        "vector": vector_results,
        "bm25": bm25_results,
    })

    # Chunk B wins because it appears in both lists.
    assert results[0]["metadata"]["chunk_id"] == 2


def test_rrf_sorts_by_fused_score():
    service = RRFService(k=60)

    vector_results = [
        make_chunk(1, "Chunk A"),
        make_chunk(2, "Chunk B"),
    ]

    bm25_results = [
        make_chunk(2, "Chunk B"),
        make_chunk(1, "Chunk A"),
    ]

    results = service.fuse({
        "vector": vector_results,
        "bm25": bm25_results,
    })

    assert results[0]["metadata"]["chunk_id"] == 1
    assert results[0]["rrf_score"] == pytest.approx(
        results[1]["rrf_score"]
    )


def test_rrf_respects_top_k():
    service = RRFService()

    results = service.fuse({
        "vector": [
            make_chunk(1, "A"),
            make_chunk(2, "B"),
        ],
        "bm25": [
            make_chunk(3, "C"),
            make_chunk(4, "D"),
        ],
    }, top_k=2)

    assert len(results) == 2


def test_rrf_returns_empty_for_empty_lists():
    service = RRFService()

    assert service.fuse({
        "vector": [],
        "bm25": [],
    }) == []


def test_rrf_rejects_invalid_k():
    with pytest.raises(ValueError, match="RRF k"):
        RRFService(k=0)


def test_rrf_rejects_invalid_top_k():
    service = RRFService()

    with pytest.raises(ValueError, match="top_k"):
        service.fuse({"vector": []}, top_k=0)


def test_rrf_does_not_count_duplicate_chunk_twice_in_one_method():
    service = RRFService()

    duplicate = make_chunk(1, "Chunk A")

    results = service.fuse({
        "vector": [duplicate, duplicate],
        "bm25": [],
    })

    assert len(results) == 1
    assert results[0]["retrieval_ranks"] == {"vector": 1}
    assert results[0]["rrf_score"] == pytest.approx(1 / 61)
