
import logging
import os
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

# from app.embeddings.huggingface_provider import (
#     HuggingFaceEmbeddingProvider,
# )

from app.embeddings.voyage_provider import VoyageEmbeddingProvider

from app.services.embedding_service import EmbeddingService
from app.services.indexing_service import IndexingService
from app.services.ingestion_service import IngestionService
from app.vectorstore.chroma_store import ChromaVectorStore
from pydantic import field_validator

from typing import Literal

from app.api.authentication import CurrentUser
from app.security.permissions import can_index_document
from app.core.document_paths import resolve_document_path

import re
from uuid import uuid4

from fastapi import File, Form, UploadFile

router = APIRouter(prefix="/ingestion", tags=["Ingestion"])
logger = logging.getLogger(__name__)

ALLOWED_UPLOAD_EXTENSIONS = {
    ".txt",
    ".pdf",
    ".docx",
    ".pptx",
}

MAX_UPLOAD_SIZE = 15 * 1024 * 1024  # 15 MB



class IndexRequest(BaseModel):
    source: str = Field(min_length=1, max_length=500)
    access_level: Literal["public", "hr"] = "public"

    @field_validator("source")
    @classmethod
    def validate_source(cls, value: str) -> str:
        from app.core.document_paths import validate_document_source
        return validate_document_source(value)

    @field_validator("access_level")
    @classmethod
    def validate_access_level(cls, value: str) -> str:
        return value.strip()

class IndexResponse(BaseModel):
    source: str
    document_id: str
    chunks_indexed: int


@lru_cache(maxsize=1)
def get_indexing_service() -> IndexingService:
    documents_dir = Path(
        os.getenv("DOCUMENTS_DIR", "data/documents")
    ).resolve()

    vector_directory = Path(
        os.getenv("VECTOR_STORE_DIR", "data/chroma")
    ).resolve()

    ingestion_service = IngestionService(
        documents_dir=documents_dir,
    )

    embedding_service = EmbeddingService(
        VoyageEmbeddingProvider(),
    )

    vector_store = ChromaVectorStore(
        persist_directory=vector_directory,
    )

    return IndexingService(
        ingestion_service=ingestion_service,
        embedding_service=embedding_service,
        vector_store=vector_store,  
    )


@router.post("/index", response_model=IndexResponse)
def index_document(
    request: IndexRequest,
    current_user: CurrentUser,
    service: IndexingService = Depends(get_indexing_service),
) -> IndexResponse:

    if not can_index_document(
        current_user.role,
        request.access_level,
    ):
        raise HTTPException(
            status_code=403,
            detail=(
                "You do not have permission to index "
                "documents at this access level."
            ),
        )

    documents_dir = Path(
        os.getenv("DOCUMENTS_DIR", "data/documents")
    ).resolve()

    try:
        file_path = resolve_document_path(
            documents_dir,
            request.source,
        )

        if not file_path.is_file():
            raise FileNotFoundError

        result = service.index_file(
            file_path,
            access_level=request.access_level,
        )

        return IndexResponse(**result)

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Document not found in the configured documents directory.",
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        logger.exception("Document indexing failed")
        raise HTTPException(
            status_code=502,
            detail="Document indexing failed. Check server logs.",
        ) from exc
        
@router.post("/upload", response_model=IndexResponse)
async def upload_document(
    current_user: CurrentUser,
    file: UploadFile = File(...),
    access_level: str = Form(default="public"),
    service: IndexingService = Depends(get_indexing_service),
) -> IndexResponse:
    """
    Upload and index a document into the shared knowledge base.

    Access is checked using the authenticated user's backend role.
    """

    if current_user is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
        )

    if access_level not in {"public", "hr"}:
        raise HTTPException(
            status_code=400,
            detail="Invalid access level",
        )

    if not can_index_document(
        current_user.role,
        access_level,
    ):
        raise HTTPException(
            status_code=403,
            detail="You cannot upload documents at this access level.",
        )

    original_name = file.filename or ""

    # Reject paths supplied as filenames.
    if (
        not original_name
        or "/" in original_name
        or "\\" in original_name
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid filename",
        )

    extension = Path(original_name).suffix.lower()

    if extension not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                "Unsupported file format. "
                "Allowed: TXT, PDF, DOCX and PPTX."
            ),
        )

    safe_name = re.sub(
        r"[^A-Za-z0-9._-]",
        "_",
        Path(original_name).name,
    )

    if safe_name.startswith("."):
        safe_name = f"document{safe_name}"

    documents_dir = Path(
        os.getenv("DOCUMENTS_DIR", "data/documents")
    ).resolve()

    # UUID prevents accidental replacement of another upload.
    relative_source = (
        f"uploads/{access_level}/"
        f"{uuid4().hex}_{safe_name}"
    )

    file_path = documents_dir / relative_source

    try:
        content = await file.read(MAX_UPLOAD_SIZE + 1)

        if not content:
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is empty",
            )

        if len(content) > MAX_UPLOAD_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File exceeds the 15 MB upload limit",
            )

        file_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        file_path.write_bytes(content)

        result = service.index_file(
            file_path=file_path,
            access_level=access_level,
        )

        return IndexResponse(**result)

    except HTTPException:
        raise

    except ValueError as exc:
        file_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        file_path.unlink(missing_ok=True)

        logger.exception("Uploaded document indexing failed")

        raise HTTPException(
            status_code=502,
            detail="Document upload or indexing failed.",
        ) from exc

    finally:
        await file.close()