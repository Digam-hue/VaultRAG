
from collections.abc import Sequence

import numpy as np


from app.services.bm25_service import BM25Service
from app.services.rrf_service import RRFService


class LocalEvaluationRetrievalService:
    """
    Evaluation-only retrieval using local sentence-transformer embeddings.

    Document and query embeddings remain in memory.
    No persistent vector database is modified.
    """

    def __init__(
        self,
        chunks: list[dict],
        batch_size: int = 8,
    ) -> None:

        if not chunks:
            raise ValueError("No indexed chunks provided")
        from app.embeddings.local_sentence_transformer import (
            LocalSentenceTransformerProvider,)
        self.provider = LocalSentenceTransformerProvider(
            batch_size=batch_size,
        )

        self.documents = [
            {
                "page_content": chunk["page_content"],
                "metadata": {
                    "source": chunk["source"],
                    "document_id": chunk["document_id"],
                    "chunk_id": chunk["chunk_id"],
                    "chunk_count": chunk["chunk_count"],
                    "access_level": chunk["access_level"],
                },
            }
            for chunk in chunks
        ]

        texts = [
            document["page_content"]
            for document in self.documents
        ]

        print(
            f"Creating local embeddings for {len(texts)} chunks..."
        )

        self.document_embeddings = np.asarray(
            self.provider.embed_documents(texts),
            dtype=np.float32,
        )

        self.bm25_service = BM25Service()
        self.rrf_service = RRFService()

        print("Local document embeddings ready.")

    def search(
        self,
        question: str,
        top_k: int = 5,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> list[dict]:

        if not question.strip():
            raise ValueError("Question cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        query_embedding = np.asarray(
            self.provider.embed_query(question),
            dtype=np.float32,
        )

        # Apply permissions BEFORE ranking results.
        allowed_indices = [
            index
            for index, document in enumerate(self.documents)
            if (
                allowed_access_levels is None
                or document["metadata"]["access_level"]
                in allowed_access_levels
            )
        ]

        if not allowed_indices:
            return []

        candidate_embeddings = self.document_embeddings[
            allowed_indices
        ]

        # Both document and query vectors are normalized.
        # Their dot product is cosine similarity.
        similarities = candidate_embeddings @ query_embedding

        ranked_positions = np.argsort(similarities)[::-1]

        results = []

        for position in ranked_positions[:top_k]:
            original_index = allowed_indices[int(position)]
            similarity = float(similarities[position])

            document = self.documents[original_index]

            results.append(
                {
                    "page_content": document["page_content"],
                    "metadata": document["metadata"],
                    "distance": 1.0 - similarity,
                    "similarity": similarity,
                }
            )

        return results

    def keyword_search(
        self,
        question: str,
        top_k: int = 5,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> list[dict]:

        if not question.strip():
            raise ValueError("Question cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        documents = [
            document
            for document in self.documents
            if (
                allowed_access_levels is None
                or document["metadata"]["access_level"]
                in allowed_access_levels
            )
        ]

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

        fused_results = self.rrf_service.fuse(
            result_lists={
                "vector": vector_results,
                "bm25": bm25_results,
            },
            top_k=top_k,
        )

        return {
            "vector_results": vector_results,
            "bm25_results": bm25_results,
            "fused_results": fused_results,
        }
