
from collections.abc import Sequence


def calculate_recall_at_k(
    retrieved: Sequence[tuple[str, str]],
    relevant: set[tuple[str, str]],
    k: int,
) -> float:
    """Fraction of all relevant chunks found in the top K results."""
    if k <= 0:
        raise ValueError("k must be greater than zero")

    if not relevant:
        raise ValueError("Relevant chunks cannot be empty")

    retrieved_top_k = set(retrieved[:k])
    return len(retrieved_top_k & relevant) / len(relevant)


def calculate_precision_at_k(
    retrieved: Sequence[tuple[str, str]],
    relevant: set[tuple[str, str]],
    k: int,
) -> float:
    """Fraction of the top K positions occupied by relevant chunks."""
    if k <= 0:
        raise ValueError("k must be greater than zero")

    retrieved_top_k = retrieved[:k]
    relevant_count = sum(
        chunk in relevant for chunk in set(retrieved_top_k)
    )

    # Use K as the denominator, even if fewer than K chunks were returned.
    return relevant_count / k


def calculate_hit_rate_at_k(
    retrieved: Sequence[tuple[str, str]],
    relevant: set[tuple[str, str]],
    k: int,
) -> float:
    """1 if at least one relevant chunk appears in top K, else 0."""
    if k <= 0:
        raise ValueError("k must be greater than zero")

    return float(any(chunk in relevant for chunk in retrieved[:k]))


def calculate_mrr_at_k(
    retrieved: Sequence[tuple[str, str]],
    relevant: set[tuple[str, str]],
    k: int,
) -> float:
    """Reciprocal rank of the first relevant chunk within top K."""
    if k <= 0:
        raise ValueError("k must be greater than zero")

    for rank, chunk in enumerate(retrieved[:k], start=1):
        if chunk in relevant:
            return 1.0 / rank

    return 0.0


def calculate_all_metrics(
    retrieved: Sequence[tuple[str, str]],
    relevant: set[tuple[str, str]],
    k: int,
) -> dict[str, float]:
    return {
        f"recall@{k}": calculate_recall_at_k(retrieved, relevant, k),
        f"precision@{k}": calculate_precision_at_k(retrieved, relevant, k),
        f"hit_rate@{k}": calculate_hit_rate_at_k(retrieved, relevant, k),
        f"mrr@{k}": calculate_mrr_at_k(retrieved, relevant, k),
    }
