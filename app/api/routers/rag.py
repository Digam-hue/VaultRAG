import os
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

# from app.embeddings.huggingface_provider import HuggingFaceEmbeddingProvider
from app.embeddings.voyage_provider import VoyageEmbeddingProvider
from app.llm.litellm_provider import LiteLLMProvider
from app.services.embedding_service import EmbeddingService
from app.services.generation_service import GenerationService
from app.services.rag_service import RAGService
from app.services.retrieval_service import RetrievalService
from app.vectorstore.chroma_store import ChromaVectorStore
from pydantic import field_validator

from app.api.dependencies.authorization import AllowedAccessLevels
from pydantic import ConfigDict

from app.services.reranker_factory import (
    build_reranking_service,
    get_rerank_candidate_k,
)

from app.services.query_rewriting_service import QueryRewritingService

from app.api.authentication import CurrentUser
from app.db.database import get_db
from app.services.conversation_service import ConversationService
from sqlalchemy.orm import Session

from app.security.input_guardrails import validate_question

from app.security.prompt_injection import PromptInjectionDetectedError

from app.services.evidence_verification_service import (
    EvidenceVerificationService,
)

router = APIRouter(
    prefix="/rag",
    tags=["RAG"],
)
class RAGRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(
        min_length=1,
        max_length=4000,
    )

    top_k: int = Field(
        default=5,
        ge=1,
        le=20,
    )

    conversation_id: int | None = Field(
        default=None,
        gt=0,
    )

    @field_validator("question")
    @classmethod
    def validate_user_question(cls, value: str) -> str:
        return validate_question(value)
    
class RetrievalCounts(BaseModel):
    vector: int
    bm25: int
    combined: int

class Citation(BaseModel):
    citation_number: int
    source: str
    document_id: str | None = None
    chunk_id: int | None = None
    page_number: int | None = None
    slide_number: int | None = None
    content_type: str | None = None
    excerpt: str


class VerifiedClaim(BaseModel):
    claim: str
    verdict: str
    evidence_ids: list[int]


class EvidenceVerification(BaseModel):
    question_relevance: str
    overall_verdict: str
    claims: list[VerifiedClaim] = Field(default_factory=list)


class RAGResponse(BaseModel):
    question: str
    rewritten_question: str
    answer: str
    sources: list[dict]
    citations: list[Citation] = Field(default_factory=list)
    retrieval_counts: RetrievalCounts
    conversation_id: int | None = None
    verification: EvidenceVerification

@lru_cache(maxsize=1)
def get_rag_service() -> RAGService:
    vector_directory = Path(
        os.getenv("VECTOR_STORE_DIR", "data/chroma")
    ).resolve()

    embedding_service = EmbeddingService(
        VoyageEmbeddingProvider()
    )

    vector_store = ChromaVectorStore(
        persist_directory=vector_directory
    )

    retrieval_service = RetrievalService(
        embedding_service=embedding_service,
        vector_store=vector_store,
        reranking_service=build_reranking_service(),
        rerank_candidate_k=get_rerank_candidate_k(),
    )

    # Reuse the same provider for rewriting and answer generation.
    llm_provider = LiteLLMProvider()

    generation_service = GenerationService(
        llm_provider=llm_provider
    )
    evidence_verification_service = (
        EvidenceVerificationService(
            llm_provider=llm_provider
        )
    )

    rewriting_enabled = (
        os.getenv("QUERY_REWRITING_ENABLED", "true").lower()
        in {"true", "1", "yes"}
    )

    query_rewriting_service = None

    if rewriting_enabled:
        query_rewriting_service = QueryRewritingService(
            llm_provider=llm_provider
        )

    return RAGService(
        retrieval_service=retrieval_service,
        generation_service=generation_service,
        query_rewriting_service=query_rewriting_service,
        evidence_verification_service=evidence_verification_service,

    )


@router.post("/ask", response_model=RAGResponse)
def ask_question(
    request: RAGRequest,
    allowed_access_levels: AllowedAccessLevels,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
    service: RAGService = Depends(get_rag_service),
):
    conversation_service = ConversationService(db)
    conversation_history = None

    # 1. Load history if a conversation_id is provided
    if request.conversation_id is not None:
        conversation_history = conversation_service.get_recent_history(
            conversation_id=request.conversation_id,
            user_id=current_user.id,
            limit=8,
        )
        if conversation_history is None:
            raise HTTPException(status_code=404, detail="Conversation not found")

    try:
        # 2. Single call: passes None when stateless, or list when stateful
        result = service.ask(
            question=request.question,
            top_k=request.top_k,
            allowed_access_levels=allowed_access_levels,
            conversation_history=conversation_history,
        )

        # 3. Persist exchange if part of a conversation
        if request.conversation_id is not None:
            conversation = conversation_service.save_exchange(
                conversation_id=request.conversation_id,
                user_id=current_user.id,
                question=request.question,
                answer=result["answer"],
            )
            if conversation is None:
                raise HTTPException(status_code=404, detail="Conversation not found")
            result["conversation_id"] = conversation.id
        else:
            result["conversation_id"] = None

        return result

    except HTTPException:
        raise
    except PromptInjectionDetectedError as exc:
        if exc.source in {"user_input", "conversation_history"}:
            raise HTTPException(
                status_code=400,
                detail="Request was rejected by security checks.",
            ) from exc
        raise HTTPException(
            status_code=502,
            detail="Retrieved content failed security checks.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="RAG generation failed. Check server logs.",
        ) from exc
