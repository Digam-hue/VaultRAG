
from evaluation.local_reranker import FlashRankTinyBertReranker


class FakeFlashRank:
    def rerank(self, request):
        return [
            {"id": "1", "score": 0.95},
            {"id": "0", "score": 0.70},
        ]


def test_flashrank_returns_correct_ranking(monkeypatch):
    from flashrank import RerankRequest

    reranker = FlashRankTinyBertReranker(
        ranker=FakeFlashRank()
    )

    results = reranker.rerank(
        query="What is annual leave?",
        documents=[
            "Employees receive 18 annual leave days.",
            "The company has an office in Hyderabad.",
        ],
        top_k=2,
    )

    assert results[0]["index"] == 1
    assert results[1]["index"] == 0
    assert results[0]["relevance_score"] == 0.95


def test_flashrank_empty_documents():
    reranker = FlashRankTinyBertReranker(
        ranker=FakeFlashRank()
    )

    assert reranker.rerank(
        query="Annual leave?",
        documents=[],
    ) == []
