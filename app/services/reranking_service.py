from collections.abc import Sequence

from app.rerankers.base import RerankerProvider


class RerankingService:
    """Apply reranking while preserving retrieved document metadata."""

    def __init__(self, provider: RerankerProvider) -> None:
        self.provider = provider

    def rerank(
        self,
        question: str,
        documents: Sequence[dict],
        top_k: int = 5,
    ) -> list[dict]:

        if not question.strip():
            raise ValueError("Question cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        if not documents:
            return []

        document_texts = [
            document.get("page_content", "")
            for document in documents
        ]

        if any(not text.strip() for text in document_texts):
            raise ValueError("Candidate documents cannot be empty")

        ranked_results = self.provider.rerank(
            query=question,
            documents=document_texts,
            top_k=top_k,
        )

        reranked_documents = []

        for rank, result in enumerate(ranked_results, start=1):
            index = result["index"]

            # Copy the original document, preserving its metadata.
            document = dict(documents[index])
            document["metadata"] = dict(
                document.get("metadata") or {}
            )

            # Keep RRF information; add reranker information.
            document["rerank_score"] = result["relevance_score"]
            document["rerank_rank"] = rank

            reranked_documents.append(document)

        return reranked_documents