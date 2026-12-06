
from collections.abc import Sequence

from app.services.generation_service import GenerationService
from app.services.retrieval_service import RetrievalService


class RAGService:
    """Coordinate hybrid retrieval and grounded answer generation."""

    def __init__(
        self,
        retrieval_service: RetrievalService,
        generation_service: GenerationService,
    ) -> None:
        self.retrieval_service = retrieval_service
        self.generation_service = generation_service

    @staticmethod
    def _chunk_key(document: dict) -> tuple:
        """Create a stable identity for a retrieved chunk."""

        metadata = document.get("metadata", {})

        document_id = metadata.get("document_id")
        chunk_id = metadata.get("chunk_id")

        if document_id is not None and chunk_id is not None:
            return ("chunk", document_id, chunk_id)

        # Fallback for documents without complete chunk metadata.
        return (
            "content",
            metadata.get("source"),
            document.get("page_content", ""),
        )

    @classmethod
    def _combine_results(
        cls,
        vector_results: list[dict],
        bm25_results: list[dict],
    ) -> list[dict]:
        """
        Keep vector ranking first, then append BM25-only chunks.
        Duplicate chunks retain scores from both retrieval methods.
        """

        combined = []
        positions = {}

        for method, results in (
            ("vector", vector_results),
            ("bm25", bm25_results),
        ):
            for result in results:
                key = cls._chunk_key(result)

                if key in positions:
                    existing = combined[positions[key]]

                    if method not in existing["retrieval_methods"]:
                        existing["retrieval_methods"].append(method)

                    # Preserve the BM25 score if the chunk also appears
                    # in vector results, without replacing its distance.
                    if method == "bm25" and "score" in result:
                        existing["score"] = result["score"]

                    continue

                item = dict(result)
                item["metadata"] = dict(result.get("metadata", {}))
                item["retrieval_methods"] = [method]

                positions[key] = len(combined)
                combined.append(item)

        return combined

    def ask(
        self,
        question: str,
        top_k: int = 5,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> dict:
        if not question.strip():
            raise ValueError("Question cannot be empty")

        retrieval_results = self.retrieval_service.hybrid_search(
            question=question,
            top_k=top_k,
            allowed_access_levels=allowed_access_levels,
        )

        vector_results = retrieval_results["vector_results"]
        bm25_results = retrieval_results["bm25_results"]

        documents = self._combine_results(
            vector_results=vector_results,
            bm25_results=bm25_results,
        )

        answer = self.generation_service.generate_answer(
            question=question,
            documents=documents,
        )

        return {
            "question": question,
            "answer": answer,
            "sources": documents,
            "retrieval_counts": {
                "vector": len(vector_results),
                "bm25": len(bm25_results),
                "combined": len(documents),
            },
        }
