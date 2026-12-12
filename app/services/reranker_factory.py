import os

from app.rerankers.voyage_provider import VoyageReranker
from app.services.reranking_service import RerankingService


def build_reranking_service() -> RerankingService | None:
    enabled = os.getenv(
        "RERANKING_ENABLED",
        "false",
    ).lower() in {"true", "1", "yes"}

    if not enabled:
        return None

    return RerankingService(
        provider=VoyageReranker(),
    )


def get_rerank_candidate_k() -> int:
    value = int(os.getenv("RERANK_CANDIDATE_K", "20"))

    if value <= 0:
        raise ValueError("RERANK_CANDIDATE_K must be positive")

    return value