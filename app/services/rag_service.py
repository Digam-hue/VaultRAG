
from collections.abc import Sequence

from app.services.generation_service import GenerationService
from app.services.retrieval_service import RetrievalService
from app.services.query_rewriting_service import QueryRewritingService


class RAGService:
    """Coordinate query rewriting, retrieval and answer generation."""

    def __init__(
        self,
        retrieval_service: RetrievalService,
        generation_service: GenerationService,
        query_rewriting_service: QueryRewritingService | None = None,
    ) -> None:
        self.retrieval_service = retrieval_service
        self.generation_service = generation_service
        self.query_rewriting_service = query_rewriting_service

    def ask(
        self,
        question: str,
        top_k: int = 5,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> dict:
        if not question.strip():
            raise ValueError("Question cannot be empty")

        # Keep the original question unchanged.
        original_question = question

        # Rewrite only when the service is configured.
        rewritten_question = original_question

        if self.query_rewriting_service is not None:
            rewritten_question = (
                self.query_rewriting_service.rewrite_query(
                    original_question
                )
            )

        # Use rewritten question for retrieval.
        retrieval_results = self.retrieval_service.hybrid_search(
            question=rewritten_question,
            top_k=top_k,
            allowed_access_levels=allowed_access_levels,
        )

        vector_results = retrieval_results["vector_results"]
        bm25_results = retrieval_results["bm25_results"]
        fused_results = retrieval_results["fused_results"]

        # Use original question for answer generation.
        answer = self.generation_service.generate_answer(
            question=original_question,
            documents=fused_results,
        )

        return {
            "question": original_question,
            "rewritten_question": rewritten_question,
            "answer": answer,
            "sources": fused_results,
            "retrieval_counts": {
                "vector": len(vector_results),
                "bm25": len(bm25_results),
                "combined": len(fused_results),
            },
        }
