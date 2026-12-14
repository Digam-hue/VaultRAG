
import numpy as np
import pytest

from evaluation.local_reranker import LocalCrossEncoderReranker


class FakeCrossEncoder:
    def predict(
        self,
        pairs,
        batch_size=8,
        show_progress_bar=False,
    ):
        assert len(pairs) == 3

        return np.array([0.2, 0.9, 0.5])


def test_local_reranker_sorts_by_relevance():
    reranker = LocalCrossEncoderReranker(
        model=FakeCrossEncoder(),
    )

    results = reranker.rerank(
        query="What is the annual leave policy?",
        documents=[
            "Employees can request leave through a portal.",
            "Employees receive 18 days of annual leave.",
            "The office is located in Nuzvid.",
        ],
        top_k=2,
    )

    assert len(results) == 2

    assert results[0] == {
        "index": 1,
        "relevance_score": pytest.approx(0.9),
    }

    assert results[1] == {
        "index": 2,
        "relevance_score": pytest.approx(0.5),
    }


def test_local_reranker_rejects_empty_query():
    reranker = LocalCrossEncoderReranker(
        model=FakeCrossEncoder(),
    )

    with pytest.raises(ValueError, match="Query"):
        reranker.rerank(
            query=" ",
            documents=["Some document"],
        )


def test_local_reranker_rejects_invalid_top_k():
    reranker = LocalCrossEncoderReranker(
        model=FakeCrossEncoder(),
    )

    with pytest.raises(ValueError, match="top_k"):
        reranker.rerank(
            query="annual leave",
            documents=["Some document"],
            top_k=0,
        )


def test_local_reranker_returns_empty_for_empty_documents():
    reranker = LocalCrossEncoderReranker(
        model=FakeCrossEncoder(),
    )

    assert reranker.rerank(
        query="annual leave",
        documents=[],
    ) == []
