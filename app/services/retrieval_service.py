
from collections.abc import Sequence

from app.services.embedding_service import EmbeddingService
from app.services.bm25_service import BM25Service
from app.vectorstore.base import VectorStore


class RetrievalService:
    """Retrieve relevant chunks using vector and keyword search."""

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
        bm25_service: BM25Service | None = None,
    ) -> None:
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.bm25_service = bm25_service or BM25Service()

    def search(
        self,
        question: str,
        top_k: int = 5,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> list[dict]:
        """Existing vector similarity search."""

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

        # Chroma applies permissions before BM25 receives the corpus.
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
        """Run vector and BM25 retrieval independently."""

        vector_results = self.search(
            question=question,
            top_k=top_k,
            allowed_access_levels=allowed_access_levels,
        )

        bm25_results = self.keyword_search(
            question=question,
            top_k=top_k,
            allowed_access_levels=allowed_access_levels,
        )

        return {
            "vector_results": vector_results,
            "bm25_results": bm25_results,
        }
