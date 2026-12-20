from collections.abc import Sequence
import time

import numpy as np

from app.embeddings.local_sentence_transformer import (
    LocalSentenceTransformerProvider,
)
from app.services.bm25_service import BM25Service
from app.services.rrf_service import RRFService
from app.services.reranking_service import RerankingService


class ChunkingEvaluationRetrievalService:
    """Local-only hybrid retrieval over one chunking strategy's corpus."""

    def __init__(
        self,
        chunks: list[dict],
        batch_size: int = 8,
        reranking_service: RerankingService | None = None,
        rerank_candidate_k: int = 20,
        embedding_provider: LocalSentenceTransformerProvider | None = None,
    ) -> None:
        if not chunks:
            raise ValueError("No chunks provided")

        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero")

        if rerank_candidate_k <= 0:
            raise ValueError("rerank_candidate_k must be greater than zero")

        self.reranking_service = reranking_service
        self.rerank_candidate_k = rerank_candidate_k
        self.provider = embedding_provider or LocalSentenceTransformerProvider(
            batch_size=batch_size,
        )

        # 1. Normalize input chunks into self.documents
        self.documents = [
            {
                "page_content": chunk["page_content"],
                "metadata": dict(chunk.get("metadata") or {}),
            }
            for chunk in chunks
        ]

        # 2. Precompute document embeddings for vector search
        texts = [doc["page_content"] for doc in self.documents]
        self.document_embeddings = np.asarray(
            self.provider.embed_documents(texts),
            dtype=np.float32,
        )

        # 3. Initialize BM25 and RRF services
        self.bm25_service = BM25Service()
        self.rrf_service = RRFService()

    def _authorized_indices(
        self,
        allowed_access_levels: Sequence[str] | None,
    ) -> list[int]:
        return [
            index
            for index, document in enumerate(self.documents)
            if (
                allowed_access_levels is None
                or document["metadata"]["access_level"]
                in allowed_access_levels
            )
        ]

    def search(
        self,
        question: str,
        top_k: int = 10,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> list[dict]:
        if not question.strip():
            raise ValueError("Question cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        allowed_indices = self._authorized_indices(
            allowed_access_levels
        )

        if not allowed_indices:
            return []

        query_vector = np.asarray(
            self.provider.embed_query(question),
            dtype=np.float32,
        )

        similarities = (
            self.document_embeddings[allowed_indices] @ query_vector
        )

        ranked_positions = np.argsort(
            -similarities,
            kind="stable",
        )

        results = []

        for position in ranked_positions[:top_k]:
            original_index = allowed_indices[int(position)]
            document = self.documents[original_index]
            similarity = float(similarities[position])

            results.append({
                "page_content": document["page_content"],
                "metadata": dict(document["metadata"]),
                "similarity": similarity,
                "distance": 1.0 - similarity,
            })

        return results

    def keyword_search(
        self,
        question: str,
        top_k: int = 10,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> list[dict]:
        if not question.strip():
            raise ValueError("Question cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        allowed_indices = self._authorized_indices(
            allowed_access_levels
        )

        authorized_documents = [
            self.documents[index]
            for index in allowed_indices
        ]

        return self.bm25_service.search(
            question=question,
            documents=authorized_documents,
            top_k=top_k,
        )

    def hybrid_search(
        self,
        question: str,
        top_k: int = 10,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> dict:
        if not question.strip():
            raise ValueError("Question cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        candidate_k = (
            max(top_k, self.rerank_candidate_k)
            if self.reranking_service is not None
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

        candidate_results = self.rrf_service.fuse(
            result_lists={
                "vector": vector_results,
                "bm25": bm25_results,
            },
            top_k=candidate_k,
        )

        rerank_latency_ms = 0.0

        if self.reranking_service is not None:
            started = time.perf_counter()

            fused_results = self.reranking_service.rerank(
                question=question,
                documents=candidate_results,
                top_k=top_k,
            )

            rerank_latency_ms = (
                time.perf_counter() - started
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
