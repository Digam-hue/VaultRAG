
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
        print("RETRIEVAL RESULTS:", retrieval_results)

        vector_results = retrieval_results["vector_results"]
        bm25_results = retrieval_results["bm25_results"]
        fused_results = retrieval_results["fused_results"]

        answer = self.generation_service.generate_answer(
            question=question,
            documents=fused_results,
        )

        return {
            "question": question,
            "answer": answer,
            "sources": fused_results,
            "retrieval_counts": {
                "vector": len(vector_results),
                "bm25": len(bm25_results),
                "combined": len(fused_results),
            },
        }
