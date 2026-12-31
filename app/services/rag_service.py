
import re
from collections.abc import Sequence

from app.services.generation_service import GenerationService
from app.services.retrieval_service import RetrievalService
from app.services.query_rewriting_service import QueryRewritingService
from app.observability.tracing import trace_span

from app.security.input_guardrails import validate_question

from app.services.evidence_verification_service import (
    EvidenceVerificationService,
    ABSTENTION_ANSWER,
)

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
        evidence_verification_service: (
            EvidenceVerificationService | None
        ) = None,
    ) -> None:
        self.retrieval_service = retrieval_service
        self.generation_service = generation_service
        self.query_rewriting_service = query_rewriting_service
        self.evidence_verification_service = (
            evidence_verification_service
        )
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

            if not metadata.get("source"):
                continue

            if citation_id not in seen_ids:
                referenced_ids.append(citation_id)
                seen_ids.add(citation_id)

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

        question = validate_question(question)

        original_question = question
        rewritten_question = original_question

        history_turns = len(conversation_history or [])

        # Only non-sensitive metadata is recorded.
        root_inputs = {
            "question_length": len(original_question),
            "top_k": top_k,
            "conversation_turns": history_turns,
            "has_conversation": conversation_history is not None,
        }

        root_metadata = {
            "component": "vaultrag",
            "query_rewriting_enabled": (
                self.query_rewriting_service is not None
            ),
        }

        with trace_span(
            name="rag_request",
            inputs=root_inputs,
            metadata=root_metadata,
        ) as root_run:

            # ------------------------------------------
            # 1. Query rewriting
            # ------------------------------------------

            if self.query_rewriting_service is not None:

                rewrite_inputs = {
                    "question_length": len(original_question),
                    "conversation_turns": history_turns,
                }

                with trace_span(
                    name="query_rewriting",
                    inputs=rewrite_inputs,
                ) as rewrite_run:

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

                    if rewrite_run:
                        rewrite_run.end(
                            outputs={
                                "rewritten_query_length": len(
                                    rewritten_question
                                ),
                                "query_changed": (
                                    rewritten_question != original_question
                                ),
                            }
                        )

            # ------------------------------------------
            # 2. Hybrid retrieval + optional reranking
            # ------------------------------------------

            retrieval_inputs = {
                "query_length": len(rewritten_question),
                "top_k": top_k,
                "allowed_access_level_count": len(
                    allowed_access_levels or []
                ),
            }

            with trace_span(
                name="hybrid_retrieval",
                inputs=retrieval_inputs,
            ) as retrieval_run:

                retrieval_results = (
                    self.retrieval_service.hybrid_search(
                        question=rewritten_question,
                        top_k=top_k,
                        allowed_access_levels=allowed_access_levels,
                    )
                )

                vector_results = retrieval_results["vector_results"]
                bm25_results = retrieval_results["bm25_results"]
                fused_results = retrieval_results["fused_results"]

                if retrieval_run:
                    retrieval_run.end(
                        outputs={
                            "vector_count": len(vector_results),
                            "bm25_count": len(bm25_results),
                            "candidate_count": len(
                                retrieval_results.get(
                                    "candidate_results", []
                                )
                            ),
                            "final_result_count": len(fused_results),
                            "reranked": retrieval_results.get(
                                "reranked", False
                            ),
                            "rerank_latency_ms": retrieval_results.get(
                                "rerank_latency_ms", 0.0
                            ),
                        }
                    )

            # ------------------------------------------
            # 3. Answer generation
            # ------------------------------------------

            generation_inputs = {
                "question_length": len(original_question),
                "evidence_count": len(fused_results),
                "conversation_turns": history_turns,
            }

            with trace_span(
                name="answer_generation",
                inputs=generation_inputs,
                run_type="chain",
            ) as generation_run:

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

                if generation_run:
                    generation_run.end(
                        outputs={
                            "answer_length": len(answer),
                            "evidence_count": len(fused_results),
                        }
                    )
            verification = {
                "question_relevance": "not_checked",
                "overall_verdict": "not_checked",
                "claims": [],
            }

            if self.evidence_verification_service is not None:
                try:
                    verification = self.evidence_verification_service.verify(
                        question=original_question,
                        answer=answer,
                        documents=fused_results,
                    )

                    acceptable_verdicts = {
                        "supported",
                        "conflicting_evidence",
                    }

                    if (
                        verification["question_relevance"] != "relevant"
                        or verification["overall_verdict"]
                        not in acceptable_verdicts
                    ):
                        answer = ABSTENTION_ANSWER

                except Exception:
                    # Fail closed: do not return an unverified draft answer.
                    answer = ABSTENTION_ANSWER

                    verification = {
                        "question_relevance": "not_checked",
                        "overall_verdict": "verification_unavailable",
                        "claims": [],
                    }
            # ------------------------------------------
            # 4. Citation validation
            # ------------------------------------------

            answer, citations = self._build_citations(
                answer=answer,
                documents=fused_results,
            )

            result = {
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
                "verification": verification,
                
            }

            # No raw answer, documents or source paths.
            if root_run:
                root_run.end(
                    outputs={
                        "answer_length": len(answer),
                        "citation_count": len(citations),
                        "retrieval_counts": result["retrieval_counts"],
                    }
                )

            return result
