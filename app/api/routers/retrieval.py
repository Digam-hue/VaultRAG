
import logging
import os
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.embeddings.voyage_provider import VoyageEmbeddingProvider
from app.services.embedding_service import EmbeddingService
from app.services.retrieval_service import RetrievalService
from app.vectorstore.chroma_store import ChromaVectorStore

from app.api.dependencies.authorization import AllowedAccessLevels

from app.services.reranker_factory import (
    build_reranking_service,
    get_rerank_candidate_k,
)


router = APIRouter(prefix="/retrieval", tags=["Retrieval"])
logger = logging.getLogger(__name__)


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=10_000)
    top_k: int = Field(default=5, ge=1, le=20)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Question cannot be blank")
        return value


class RetrievedChunk(BaseModel):
    page_content: str
    metadata: dict
    distance: float


class SearchResponse(BaseModel):
    question: str
    result_count: int
    results: list[RetrievedChunk]


class BM25RetrievedChunk(BaseModel):
    page_content: str
    metadata: dict
    score: float


class HybridSearchResponse(BaseModel):
    question: str

    # Individual retrieval results
    vector_result_count: int
    bm25_result_count: int

    # RRF candidate results before reranking
    candidate_result_count: int

    # Final results after reranking (or RRF if disabled)
    fused_result_count: int

    # Whether reranking was actually applied
    reranked: bool

    vector_results: list[RetrievedChunk]
    bm25_results: list[BM25RetrievedChunk]

    candidate_results: list[dict]
    fused_results: list[dict]


@lru_cache(maxsize=1)
def get_retrieval_service() -> RetrievalService:
    provider = VoyageEmbeddingProvider()
    embedding_service = EmbeddingService(provider)

    persist_directory = Path(
        os.getenv("VECTOR_STORE_DIR", "data/chroma")
    )

    vector_store = ChromaVectorStore(
        persist_directory=persist_directory,
    )

    return RetrievalService(
        embedding_service=embedding_service,
        vector_store=vector_store,
        reranking_service=build_reranking_service(),
        rerank_candidate_k=get_rerank_candidate_k(),
    )


@router.post("/search", response_model=SearchResponse)
def search_documents(
    request: SearchRequest,
    allowed_access_levels: AllowedAccessLevels,
    service: RetrievalService = Depends(get_retrieval_service),
) -> SearchResponse:
    try:
        results = service.search(
            question=request.question,
            top_k=request.top_k,
            allowed_access_levels=allowed_access_levels,
        )

        return SearchResponse(
            question=request.question,
            result_count=len(results),
            results=results,
        )

    except Exception as exc:
        logger.exception("Document retrieval failed")
        raise HTTPException(
            status_code=502,
            detail="Document retrieval failed. Check server logs.",
        ) from exc


@router.post(
    "/hybrid-search",
    response_model=HybridSearchResponse,
)
def hybrid_search_documents(
    request: SearchRequest,
    allowed_access_levels: AllowedAccessLevels,
    service: RetrievalService = Depends(get_retrieval_service),
) -> HybridSearchResponse:
    try:
        results = service.hybrid_search(
            question=request.question,
            top_k=request.top_k,
            allowed_access_levels=allowed_access_levels,
        )

        vector_results = results["vector_results"]
        bm25_results = results["bm25_results"]
        candidate_results = results["candidate_results"]
        fused_results = results["fused_results"]

        return HybridSearchResponse(
            question=request.question,

            vector_result_count=len(vector_results),
            bm25_result_count=len(bm25_results),
            candidate_result_count=len(candidate_results),
            fused_result_count=len(fused_results),

            reranked=results["reranked"],

            vector_results=vector_results,
            bm25_results=bm25_results,
            candidate_results=candidate_results,
            fused_results=fused_results,
        )

    except Exception as exc:
        logger.exception("Hybrid document retrieval failed")
        raise HTTPException(
            status_code=502,
            detail="Hybrid retrieval failed. Check server logs.",
        ) from exc
