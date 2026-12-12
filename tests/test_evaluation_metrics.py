
import pytest

from evaluation.metrics import (
    calculate_recall_at_k,
    calculate_precision_at_k,
    calculate_hit_rate_at_k,
    calculate_mrr_at_k,
    calculate_all_metrics,
)


@pytest.fixture
def relevant_chunks():
    return {
        ("doc_A", "1"),
        ("doc_A", "3"),
    }


@pytest.fixture
def retrieved_chunks():
    return [
        ("doc_B", "0"),
        ("doc_A", "1"),
        ("doc_A", "3"),
        ("doc_C", "2"),
    ]


def test_recall_at_k(retrieved_chunks, relevant_chunks):
    assert calculate_recall_at_k(
        retrieved_chunks,
        relevant_chunks,
        k=2,
    ) == 0.5

    assert calculate_recall_at_k(
        retrieved_chunks,
        relevant_chunks,
        k=3,
    ) == 1.0


def test_precision_at_k(retrieved_chunks, relevant_chunks):
    assert calculate_precision_at_k(
        retrieved_chunks,
        relevant_chunks,
        k=2,
    ) == 0.5

    assert calculate_precision_at_k(
        retrieved_chunks,
        relevant_chunks,
        k=3,
    ) == pytest.approx(2 / 3)


def test_hit_rate_at_k(retrieved_chunks, relevant_chunks):
    assert calculate_hit_rate_at_k(
        retrieved_chunks,
        relevant_chunks,
        k=1,
    ) == 0.0

    assert calculate_hit_rate_at_k(
        retrieved_chunks,
        relevant_chunks,
        k=2,
    ) == 1.0


def test_mrr_at_k(retrieved_chunks, relevant_chunks):
    assert calculate_mrr_at_k(
        retrieved_chunks,
        relevant_chunks,
        k=1,
    ) == 0.0

    assert calculate_mrr_at_k(
        retrieved_chunks,
        relevant_chunks,
        k=2,
    ) == 0.5


def test_all_metrics(retrieved_chunks, relevant_chunks):
    result = calculate_all_metrics(
        retrieved_chunks,
        relevant_chunks,
        k=2,
    )

    assert result == {
        "recall@2": 0.5,
        "precision@2": 0.5,
        "hit_rate@2": 1.0,
        "mrr@2": 0.5,
    }


@pytest.mark.parametrize("k", [0, -1])
def test_metrics_reject_invalid_k(k, retrieved_chunks, relevant_chunks):
    with pytest.raises(ValueError):
        calculate_recall_at_k(
            retrieved_chunks,
            relevant_chunks,
            k,
        )


def test_recall_rejects_empty_gold_set(retrieved_chunks):
    with pytest.raises(ValueError):
        calculate_recall_at_k(
            retrieved_chunks,
            set(),
            k=3,
        )
