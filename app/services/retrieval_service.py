
import time

from collections.abc import Sequence

from app.services.embedding_service import EmbeddingService
from app.services.bm25_service import BM25Service
from app.services.rrf_service import RRFService
from app.services.reranking_service import RerankingService

from app.vectorstore.base import VectorStore

from app.security.permissions import is_document_allowed


class RetrievalService:
    """Retrieve and combine relevant chunks using secure hybrid search."""

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
        bm25_service: BM25Service | None = None,
        rrf_service: RRFService | None = None,
        reranking_service: RerankingService | None = None,
        rerank_candidate_k: int = 20,
    ) -> None:

        if rerank_candidate_k <= 0:
            raise ValueError(
                "rerank_candidate_k must be greater than zero"
            )

        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.bm25_service = bm25_service or BM25Service()
        self.rrf_service = rrf_service or RRFService()

        self.reranking_service = reranking_service
        self.rerank_candidate_k = rerank_candidate_k

    @staticmethod
    def _filter_authorized_documents(
        documents: list[dict],
        allowed_access_levels: Sequence[str] | None,
    ) -> list[dict]:
        """
        Apply a second ACL check after retrieval.

        This protects against storage adapters or retrieval
        implementations that accidentally return unauthorized chunks.
        """

        return [
            document
            for document in documents
            if isinstance(document, dict)
            and is_document_allowed(
                document.get("metadata"),
                allowed_access_levels,
            )
        ]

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

        if allowed_access_levels is not None and not allowed_access_levels:
            return []

        query_embedding = self.embedding_service.embed_query(question)

        results = self.vector_store.similarity_search(
            query_embedding=query_embedding,
            top_k=top_k,
            allowed_access_levels=allowed_access_levels,
        )

        return self._filter_authorized_documents(
            results,
            allowed_access_levels,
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

        if allowed_access_levels is not None and not allowed_access_levels:
            return []

        documents = self.vector_store.get_documents(
            allowed_access_levels=allowed_access_levels,
        )

        # Defend against an adapter that ignores the ACL filter.
        authorized_documents = self._filter_authorized_documents(
            documents,
            allowed_access_levels,
        )

        results = self.bm25_service.search(
            question=question,
            documents=authorized_documents,
            top_k=top_k,
        )

        # Validate BM25 output too, rather than trusting the BM25 adapter.
        return self._filter_authorized_documents(
            results,
            allowed_access_levels,
        )

    def hybrid_search(
        self,
        question: str,
        top_k: int = 5,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> dict:
        """Run secure hybrid retrieval, RRF fusion and optional reranking."""

        if not question.strip():
            raise ValueError("Question cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        if allowed_access_levels is not None and not allowed_access_levels:
            return {
                "vector_results": [],
                "bm25_results": [],
                "candidate_results": [],
                "fused_results": [],
                "reranked": self.reranking_service is not None,
                "rerank_latency_ms": 0.0,
            }

        candidate_k = (
            max(top_k, self.rerank_candidate_k)
            if self.reranking_service
            else top_k
        )

        # 1. Vector retrieval with defensive ACL filtering.
        vector_results = self.search(
            question=question,
            top_k=candidate_k,
            allowed_access_levels=allowed_access_levels,
        )

        # 2. BM25 retrieval with defensive ACL filtering.
        bm25_results = self.keyword_search(
            question=question,
            top_k=candidate_k,
            allowed_access_levels=allowed_access_levels,
        )

        # 3. RRF only receives authorized documents.
        candidate_results = self.rrf_service.fuse(
            result_lists={
                "vector": vector_results,
                "bm25": bm25_results,
            },
            top_k=candidate_k,
        )

        # Additional validation before reranking.
        candidate_results = self._filter_authorized_documents(
            candidate_results,
            allowed_access_levels,
        )

        rerank_latency_ms = 0.0

        # 4. Reranking only receives authorized documents.
        if self.reranking_service:
            start_time = time.perf_counter()

            reranked_results = self.reranking_service.rerank(
                question=question,
                documents=candidate_results,
                top_k=top_k,
            )

            rerank_latency_ms = (
                time.perf_counter() - start_time
            ) * 1000

            fused_results = self._filter_authorized_documents(
                reranked_results,
                allowed_access_levels,
            )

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
