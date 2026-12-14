
from collections.abc import Sequence

from app.services.embedding_service import EmbeddingService
from app.services.bm25_service import BM25Service
from app.services.rrf_service import RRFService
from app.vectorstore.base import VectorStore

from app.services.reranking_service import RerankingService

import time

class RetrievalService:
    """Retrieve and combine relevant chunks using hybrid search."""

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
        bm25_service: BM25Service | None = None,
        rrf_service: RRFService | None = None,
        reranking_service: RerankingService | None = None,
        rerank_candidate_k: int = 20,
        
    ) -> None:
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.bm25_service = bm25_service or BM25Service()
        self.rrf_service = rrf_service or RRFService()
        
        if rerank_candidate_k <= 0:
            raise ValueError("rerank_candidate_k must be greater than zero")

        self.reranking_service = reranking_service
        self.rerank_candidate_k = rerank_candidate_k

    def search(
        self,
        question: str,
        top_k: int = 5,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> list[dict]:
        """Retrieve chunks using vector similarity."""

        if not question.strip():
            raise ValueError("Question cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        query_embedding = self.embedding_service.embed_query(question)

        return self.vector_store.similarity_search(
            query_embedding=query_embedding,
            top_k=top_k,
            allowed_access_levels=allowed_access_levels,
        )

    def keyword_search(
        self,
        question: str,
        top_k: int = 5,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> list[dict]:
        """Retrieve chunks using BM25 keyword ranking."""

        if not question.strip():
            raise ValueError("Question cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        documents = self.vector_store.get_documents(
            allowed_access_levels=allowed_access_levels,
        )

        return self.bm25_service.search(
            question=question,
            documents=documents,
            top_k=top_k,
        )

    def hybrid_search(
    self,
    question: str,
    top_k: int = 5,
    allowed_access_levels: Sequence[str] | None = None,
) -> dict:
        """Run hybrid retrieval, RRF fusion and optional reranking."""

        if not question.strip():
            raise ValueError("Question cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        # Reranking needs a larger candidate pool.
        candidate_k = (
            max(top_k, self.rerank_candidate_k)
            if self.reranking_service
            else top_k
        )

        vector_results = self.search(
            question=question,
            top_k=candidate_k,
            allowed_access_levels=allowed_access_levels,
        )

        bm25_results = self.keyword_search(
            question=question,
            top_k=candidate_k,
            allowed_access_levels=allowed_access_levels,
        )

        # RRF ranking BEFORE reranking.
        candidate_results = self.rrf_service.fuse(
            result_lists={
                "vector": vector_results,
                "bm25": bm25_results,
            },
            top_k=candidate_k,
        )

        rerank_latency_ms = 0.0

        if self.reranking_service:
            start_time = time.perf_counter()

            # Ranking AFTER reranking.
            fused_results = self.reranking_service.rerank(
                question=question,
                documents=candidate_results,
                top_k=top_k,
            )

            rerank_latency_ms = (
                time.perf_counter() - start_time
            ) * 1000

        else:
            fused_results = candidate_results[:top_k]

        return {
            "vector_results": vector_results,
            "bm25_results": bm25_results,
            "candidate_results": candidate_results,
            "fused_results": fused_results,
            "reranked": self.reranking_service is not None,
            "rerank_latency_ms": rerank_latency_ms,
        }