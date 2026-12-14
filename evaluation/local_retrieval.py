
# from collections.abc import Sequence

# import numpy as np


# from app.services.bm25_service import BM25Service
# from app.services.rrf_service import RRFService


# class LocalEvaluationRetrievalService:
#     """
#     Evaluation-only retrieval using local sentence-transformer embeddings.

#     Document and query embeddings remain in memory.
#     No persistent vector database is modified.
#     """

#     def __init__(
#         self,
#         chunks: list[dict],
#         batch_size: int = 8,
#     ) -> None:

#         if not chunks:
#             raise ValueError("No indexed chunks provided")
#         from app.embeddings.local_sentence_transformer import (
#             LocalSentenceTransformerProvider,)
#         self.provider = LocalSentenceTransformerProvider(
#             batch_size=batch_size,
#         )

#         self.documents = [
#             {
#                 "page_content": chunk["page_content"],
#                 "metadata": {
#                     "source": chunk["source"],
#                     "document_id": chunk["document_id"],
#                     "chunk_id": chunk["chunk_id"],
#                     "chunk_count": chunk["chunk_count"],
#                     "access_level": chunk["access_level"],
#                 },
#             }
#             for chunk in chunks
#         ]

#         texts = [
#             document["page_content"]
#             for document in self.documents
#         ]

#         print(
#             f"Creating local embeddings for {len(texts)} chunks..."
#         )

#         self.document_embeddings = np.asarray(
#             self.provider.embed_documents(texts),
#             dtype=np.float32,
#         )

#         self.bm25_service = BM25Service()
#         self.rrf_service = RRFService()

#         print("Local document embeddings ready.")

#     def search(
#         self,
#         question: str,
#         top_k: int = 5,
#         allowed_access_levels: Sequence[str] | None = None,
#     ) -> list[dict]:

#         if not question.strip():
#             raise ValueError("Question cannot be empty")

#         if top_k <= 0:
#             raise ValueError("top_k must be greater than zero")

#         query_embedding = np.asarray(
#             self.provider.embed_query(question),
#             dtype=np.float32,
#         )

#         # Apply permissions BEFORE ranking results.
#         allowed_indices = [
#             index
#             for index, document in enumerate(self.documents)
#             if (
#                 allowed_access_levels is None
#                 or document["metadata"]["access_level"]
#                 in allowed_access_levels
#             )
#         ]

#         if not allowed_indices:
#             return []

#         candidate_embeddings = self.document_embeddings[
#             allowed_indices
#         ]

#         # Both document and query vectors are normalized.
#         # Their dot product is cosine similarity.
#         similarities = candidate_embeddings @ query_embedding

#         ranked_positions = np.argsort(similarities)[::-1]

#         results = []

#         for position in ranked_positions[:top_k]:
#             original_index = allowed_indices[int(position)]
#             similarity = float(similarities[position])

#             document = self.documents[original_index]

#             results.append(
#                 {
#                     "page_content": document["page_content"],
#                     "metadata": document["metadata"],
#                     "distance": 1.0 - similarity,
#                     "similarity": similarity,
#                 }
#             )

#         return results

#     def keyword_search(
#         self,
#         question: str,
#         top_k: int = 5,
#         allowed_access_levels: Sequence[str] | None = None,
#     ) -> list[dict]:

#         if not question.strip():
#             raise ValueError("Question cannot be empty")

#         if top_k <= 0:
#             raise ValueError("top_k must be greater than zero")

#         documents = [
#             document
#             for document in self.documents
#             if (
#                 allowed_access_levels is None
#                 or document["metadata"]["access_level"]
#                 in allowed_access_levels
#             )
#         ]

#         return self.bm25_service.search(
#             question=question,
#             documents=documents,
#             top_k=top_k,
#         )

#     def hybrid_search(
#         self,
#         question: str,
#         top_k: int = 5,
#         allowed_access_levels: Sequence[str] | None = None,
#     ) -> dict:

#         vector_results = self.search(
#             question=question,
#             top_k=top_k,
#             allowed_access_levels=allowed_access_levels,
#         )

#         bm25_results = self.keyword_search(
#             question=question,
#             top_k=top_k,
#             allowed_access_levels=allowed_access_levels,
#         )

#         fused_results = self.rrf_service.fuse(
#             result_lists={
#                 "vector": vector_results,
#                 "bm25": bm25_results,
#             },
#             top_k=top_k,
#         )

#         return {
#             "vector_results": vector_results,
#             "bm25_results": bm25_results,
#             "fused_results": fused_results,
#         }

from collections.abc import Sequence
import time

import numpy as np

from app.embeddings.local_sentence_transformer import (
    LocalSentenceTransformerProvider,
)
from app.services.bm25_service import BM25Service
from app.services.rrf_service import RRFService
from app.services.reranking_service import RerankingService


class LocalEvaluationRetrievalService:
    """
    Evaluation-only retrieval pipeline.

    Local embedding -> Vector + BM25 -> RRF -> Local Cross-Encoder.

    Does not access or modify Chroma.
    Does not make external API calls.
    """

    def __init__(
        self,
        chunks: list[dict],
        batch_size: int = 8,
        reranking_service: RerankingService | None = None,
        rerank_candidate_k: int = 20,
    ) -> None:

        if not chunks:
            raise ValueError("No indexed chunks provided")

        if rerank_candidate_k <= 0:
            raise ValueError(
                "rerank_candidate_k must be greater than zero"
            )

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

        print(f"Embedding {len(texts)} chunks locally...")

        self.document_embeddings = np.asarray(
            self.provider.embed_documents(texts),
            dtype=np.float32,
        )

        self.bm25_service = BM25Service()
        self.rrf_service = RRFService()

        self.reranking_service = reranking_service
        self.rerank_candidate_k = rerank_candidate_k

        print("Local retrieval index ready.")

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

        # Apply ACL filtering before ranking.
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

        # Normalized vectors: dot product = cosine similarity.
        similarities = candidate_embeddings @ query_embedding

        ranked_positions = np.argsort(-similarities, kind="stable")

        results = []

        for position in ranked_positions[:top_k]:
            original_index = allowed_indices[int(position)]
            document = self.documents[original_index]

            similarity = float(similarities[position])

            results.append({
                "page_content": document["page_content"],
                "metadata": dict(document["metadata"]),
                "distance": 1.0 - similarity,
                "similarity": similarity,
            })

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

        authorized_documents = [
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
            documents=authorized_documents,
            top_k=top_k,
        )

    def hybrid_search(
        self,
        question: str,
        top_k: int = 5,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> dict:

        if not question.strip():
            raise ValueError("Question cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        # Retrieve more candidates when reranking is enabled.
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

        # Original RRF ranking, before reranking.
        candidate_results = self.rrf_service.fuse(
            result_lists={
                "vector": vector_results,
                "bm25": bm25_results,
            },
            top_k=candidate_k,
        )

        rerank_latency_ms = 0.0

        if self.reranking_service is not None:
            start_time = time.perf_counter()

            # New ranking using the local cross-encoder.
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
