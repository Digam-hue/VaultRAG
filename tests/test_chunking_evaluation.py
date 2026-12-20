
import pytest

from evaluation.chunking_metrics import (
    passage_coverage,
    retrieved_passage_keys,
)
from evaluation.chunking_evaluator import ChunkingEvaluationRunner


def test_passage_coverage_detects_shared_content():
    gold = "Employees can carry forward twelve unused annual leave days."
    retrieved = "Twelve unused annual leave days can be carried forward."

    score = passage_coverage(retrieved, gold)

    assert score > 0.5


def test_passage_coverage_returns_zero_for_unrelated_text():
    score = passage_coverage(
        retrieved_text="Monthly revenue and sales targets.",
        gold_text="Employees receive annual leave benefits.",
    )

    assert score == 0.0


def test_retrieved_passage_keys_matches_gold_by_text():
    gold_passages = [
        {
            "source": "HR/leave_policy.txt",
            "document_id": "doc-1",
            "chunk_id": "0",
            "page_content": (
                "Employees can carry forward twelve unused annual "
                "leave days into the following year."
            ),
        }
    ]

    retrieved = [
        {
            "page_content": (
                "Twelve unused annual leave days can be carried forward."
            ),
            "metadata": {
                "source": "HR/leave_policy.txt",
                "chunk_id": 7,
            },
        }
    ]

    keys = retrieved_passage_keys(
        retrieved=retrieved,
        gold_passages=gold_passages,
        overlap_threshold=0.25,
    )

    assert keys == [("doc-1", "0")]


def test_retrieved_passage_keys_does_not_credit_duplicate_gold_twice():
    gold_passages = [
        {
            "source": "HR/leave_policy.txt",
            "document_id": "doc-1",
            "chunk_id": "0",
            "page_content": (
                "Employees can carry forward twelve unused annual "
                "leave days into the following year."
            ),
        }
    ]

    retrieved = [
        {
            "page_content": "Twelve unused annual leave days.",
            "metadata": {
                "source": "HR/leave_policy.txt",
                "chunk_id": 1,
            },
        },
        {
            "page_content": "Annual leave days can be carried forward.",
            "metadata": {
                "source": "HR/leave_policy.txt",
                "chunk_id": 2,
            },
        },
    ]

    keys = retrieved_passage_keys(
        retrieved=retrieved,
        gold_passages=gold_passages,
        overlap_threshold=0.25,
    )

    assert keys[0] == ("doc-1", "0")
    assert keys[1][0] == "__unmatched__"


class FakeRetrievalService:
    def hybrid_search(
        self,
        question,
        top_k=10,
        allowed_access_levels=None,
    ):
        result = {
            "page_content": (
                "Employees can carry forward twelve unused annual leave days."
            ),
            "metadata": {
                "source": "HR/leave_policy.txt",
                "document_id": "doc-1",
                "chunk_id": 10,
                "access_level": "hr",
            },
        }

        return {
            "vector_results": [result],
            "bm25_results": [result],
            "candidate_results": [result],
            "fused_results": [result],
            "reranked": False,
            "rerank_latency_ms": 0.0,
        }


def test_chunking_evaluator_calculates_metrics():
    dataset = {
        "dataset_name": "test",
        "queries": [
            {
                "query_id": "HR_001",
                "department": "HR",
                "query": "How many leave days can be carried forward?",
                "expected_answer": "Twelve days.",
                "evaluation_role": "hr",
                "relevant_chunks": [
                    {
                        "source": "HR/leave_policy.txt",
                        "document_id": "doc-1",
                        "chunk_id": 0,
                        "access_level": "hr",
                    }
                ],
            }
        ],
    }

    gold_passages = [
        {
            "source": "HR/leave_policy.txt",
            "document_id": "doc-1",
            "chunk_id": "0",
            "page_content": (
                "Employees can carry forward twelve unused annual leave days."
            ),
        }
    ]

    evaluator = ChunkingEvaluationRunner(
        retrieval_service=FakeRetrievalService(),
        access_resolver=lambda role: ("public", "hr"),
        gold_passages=gold_passages,
    )

    results = evaluator.run(
        dataset=dataset,
        top_k=10,
    )

    assert results["query_count"] == 1
    assert results["overall"]["hybrid"]["recall@1"] == 1.0
    assert results["overall"]["hybrid"]["mrr@1"] == 1.0


def test_chunking_evaluator_rejects_permission_leakage():
    class LeakyRetrievalService:
        def hybrid_search(self, **kwargs):
            result = {
                "page_content": "Confidential HR content.",
                "metadata": {
                    "source": "HR/leave_policy.txt",
                    "document_id": "doc-1",
                    "chunk_id": 1,
                    "access_level": "hr",
                },
            }

            return {
                "vector_results": [result],
                "bm25_results": [result],
                "candidate_results": [result],
                "fused_results": [result],
                "reranked": False,
            }

    dataset = {
        "dataset_name": "test",
        "queries": [
            {
                "query_id": "PUB_001",
                "department": "General",
                "query": "What is the leave policy?",
                "expected_answer": "Not available.",
                "evaluation_role": "public",
                "relevant_chunks": [
                    {
                        "source": "HR/leave_policy.txt",
                        "document_id": "doc-1",
                        "chunk_id": 0,
                        "access_level": "hr",
                    }
                ],
            }
        ],
    }

    evaluator = ChunkingEvaluationRunner(
        retrieval_service=LeakyRetrievalService(),
        access_resolver=lambda role: ("public",),
        gold_passages=[
            {
                "source": "HR/leave_policy.txt",
                "document_id": "doc-1",
                "chunk_id": "0",
                "page_content": "Confidential HR content.",
            }
        ],
    )

    with pytest.raises(PermissionError, match="Permission leakage"):
        evaluator.run(dataset, top_k=10)
