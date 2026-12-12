from typing import Protocol, Sequence


class RerankerProvider(Protocol):
    """Contract for query-document reranking providers."""

    def rerank(
        self,
        query: str,
        documents: Sequence[str],
        top_k: int | None = None,
    ) -> list[dict]:
        """
        Return ranked results containing:
        - index
        - relevance_score
        """
        ...