
import re
from collections.abc import Sequence

from app.services.generation_service import GenerationService
from app.services.retrieval_service import RetrievalService
from app.services.query_rewriting_service import QueryRewritingService


CITATION_PATTERN = re.compile(
    r"(?:\[|\u3010)(\d+)(?:\]|\u3011)"
)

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

    @staticmethod
    def _build_citations(
        answer: str,
        documents: Sequence[dict],
    ) -> tuple[str, list[dict]]:
        """Keep only citations that reference retrieved documents."""

        evidence_by_id = {
            str(index): document
            for index, document in enumerate(documents, start=1)
        }

        referenced_ids = []
        seen_ids = set()

        for match in CITATION_PATTERN.finditer(answer):
            citation_id = match.group(1)

            if citation_id not in evidence_by_id:
                continue

            document = evidence_by_id[citation_id]
            metadata = document.get("metadata", {})

            # A source path is required for a usable citation.
            if not metadata.get("source"):
                continue

            if citation_id not in seen_ids:
                referenced_ids.append(citation_id)
                seen_ids.add(citation_id)

        # Remove fabricated or unusable citation markers.
        def validate_marker(match: re.Match) -> str:
            citation_id = match.group(1)

            if citation_id in seen_ids:
                return f"[{citation_id}]"

            return ""

        validated_answer = CITATION_PATTERN.sub(
            validate_marker,
            answer,
        )

        citations = []

        for citation_id in referenced_ids:
            document = evidence_by_id[citation_id]
            metadata = document.get("metadata", {})

            citations.append(
                {
                    "citation_number": int(citation_id),
                    "source": metadata["source"],
                    "document_id": metadata.get("document_id"),
                    "chunk_id": metadata.get("chunk_id"),
                    "page_number": metadata.get("page_number"),
                    "slide_number": metadata.get("slide_number"),
                    "content_type": metadata.get("content_type"),
                    "excerpt": document.get("page_content", "")[:500],
                }
            )

        return validated_answer.strip(), citations

    def ask(
        self,
        question: str,
        top_k: int = 5,
        allowed_access_levels: Sequence[str] | None = None,
        conversation_history: list[dict] | None = None,

    ) -> dict:
        if not question.strip():
            raise ValueError("Question cannot be empty")

        original_question = question
        rewritten_question = original_question

        if self.query_rewriting_service is not None:
            if conversation_history is None:
                rewritten_question = (
                    self.query_rewriting_service.rewrite_query(
                        original_question
                    )
                )
            else:
                rewritten_question = (
                    self.query_rewriting_service.rewrite_query(
                        original_question,
                        conversation_history=conversation_history,
                    )
                )
        retrieval_results = self.retrieval_service.hybrid_search(
            question=rewritten_question,
            top_k=top_k,
            allowed_access_levels=allowed_access_levels,
        )

        vector_results = retrieval_results["vector_results"]
        bm25_results = retrieval_results["bm25_results"]
        fused_results = retrieval_results["fused_results"]

        if conversation_history is None:
            answer = self.generation_service.generate_answer(
                question=original_question,
                documents=fused_results,
            )
        else:
            answer = self.generation_service.generate_answer(
                question=original_question,
                documents=fused_results,
                conversation_history=conversation_history,
            )

        answer, citations = self._build_citations(
            answer=answer,
            documents=fused_results,
        )

        return {
            "question": original_question,
            "rewritten_question": rewritten_question,
            "answer": answer,
            "sources": fused_results,
            "citations": citations,
            "retrieval_counts": {
                "vector": len(vector_results),
                "bm25": len(bm25_results),
                "combined": len(fused_results),
            },
        }
