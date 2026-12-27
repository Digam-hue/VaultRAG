
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from app.api.dependencies.authorization import require_admin
from app.api.routers.ingestion import get_indexing_service
from app.services.indexing_service import IndexingService
from app.db.models import User
from app.core.document_paths import validate_document_source
import logging

router = APIRouter(
    prefix="/admin/documents",
    tags=["Admin - Document Management"],
)
logger = logging.getLogger(__name__)

AdminUser = Annotated[User, Depends(require_admin)]


class AccessLevelUpdate(BaseModel):
    source: str = Field(min_length=1, max_length=500)
    access_level: Literal["public", "hr"]

    @field_validator("source")
    @classmethod
    def validate_source(cls, value: str) -> str:
        return validate_document_source(value)


class DocumentInfo(BaseModel):
    source: str
    access_level: str
    chunks_count: int
    content_hash: str | None = None


class DocumentManagementResponse(BaseModel):
    message: str
    source: str
    chunks_affected: int


@router.get("", response_model=list[DocumentInfo])
def list_documents(
    admin: AdminUser,
    service: IndexingService = Depends(get_indexing_service),
):
    return service.list_documents()


@router.patch(
    "/access",
    response_model=DocumentManagementResponse,
)
def update_document_access(
    request: AccessLevelUpdate,
    admin: AdminUser,
    service: IndexingService = Depends(get_indexing_service),
):
    updated_count = service.update_document_access_level_by_source(
        request.source,
        request.access_level,
    )

    if updated_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Indexed document not found",
        )

    return DocumentManagementResponse(
        message="Document access level updated successfully",
        source=request.source,
        chunks_affected=updated_count,
    )



@router.delete(
    "",
    response_model=DocumentManagementResponse,
)
def delete_document(
    admin: AdminUser,
    source: str = Query(min_length=1, max_length=500),
    service: IndexingService = Depends(get_indexing_service),
):
    try:
        source = validate_document_source(source)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    try:
        deleted_count = service.delete_document_by_source(source)

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        logger.exception(
            "Document deletion failed for source: %s",
            source,
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Document deletion could not be completed. "
                "Check server logs for details."
            ),
        ) from exc
    if deleted_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Indexed document not found",
        )

    return DocumentManagementResponse(
        message="Document deleted successfully",
        source=source,
        chunks_affected=deleted_count,
    )
