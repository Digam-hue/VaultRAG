
import pytest

from evaluation.evaluator import EvaluationRunner


class FakeRetrievalService:
    def hybrid_search(
        self,
        question,
        top_k=5,
        allowed_access_levels=None,
    ):
        before_reranking = [
            {
                "page_content": "Irrelevant text",
                "metadata": {
                    "document_id": "doc-2",
                    "chunk_id": "0",
                    "access_level": "public",
                    "source": "Finance/report.txt",
                },
            },
            {
                "page_content": "Annual leave is 18 days",
                "metadata": {
                    "document_id": "doc-1",
                    "chunk_id": "0",
                    "access_level": "public",
                    "source": "HR/leave.txt",
                },
            },
        ]

        after_reranking = list(reversed(before_reranking))

        return {
            "vector_results": before_reranking,
            "bm25_results": before_reranking,
            "candidate_results": before_reranking,
            "fused_results": after_reranking,
            "reranked": True,
            "rerank_latency_ms": 12.5,
        }


def fake_access_resolver(role):
    if role == "public":
        return ["public"]

    if role == "hr":
        return ["public", "hr"]

    return None


@pytest.fixture
def dataset():
    return {
        "dataset_name": "test_dataset",
        "query_count": 1,
        "queries": [
            {
                "query_id": "HR_001",
                "department": "HR",
                "query": "How many annual leave days?",
                "expected_answer": "18 days",
                "evaluation_role": "public",
                "relevant_chunks": [
                    {
                        "document_id": "doc-1",
                        "chunk_id": "0",
                        "source": "HR/leave.txt",
                        "access_level": "public",
                    }
                ],
            }
        ],
    }


def test_evaluator_compares_before_and_after_reranking(dataset):
    evaluator = EvaluationRunner(
        retrieval_service=FakeRetrievalService(),
        access_resolver=fake_access_resolver,
    )

    results = evaluator.run(dataset, top_k=5)

    assert results["reranking_enabled"] is True

    assert results["methods"] == [
        "vector",
        "bm25",
        "hybrid",
        "hybrid_reranked",
    ]

    before = results["overall"]["overall"]["hybrid"]
    after = results["overall"]["overall"]["hybrid_reranked"]

    assert before["mrr@5"] == pytest.approx(0.5)
    assert after["mrr@5"] == pytest.approx(1.0)

    assert (
        results["latency_summary"]["average_rerank_latency_ms"]
        == pytest.approx(12.5)
    )


def test_evaluator_rejects_permission_leakage(dataset):
    class LeakingRetrievalService:
        def hybrid_search(
            self,
            question,
            top_k=5,
            allowed_access_levels=None,
        ):
            unauthorized = {
                "page_content": "Confidential HR data",
                "metadata": {
                    "document_id": "secret",
                    "chunk_id": "0",
                    "access_level": "hr",
                    "source": "HR/private.txt",
                },
            }

            return {
                "vector_results": [unauthorized],
                "bm25_results": [],
                "candidate_results": [],
                "fused_results": [],
                "reranked": False,
                "rerank_latency_ms": 0.0,
            }

    evaluator = EvaluationRunner(
        retrieval_service=LeakingRetrievalService(),
        access_resolver=fake_access_resolver,
    )

    with pytest.raises(PermissionError, match="Permission leakage"):
        evaluator.run(dataset, top_k=5)
