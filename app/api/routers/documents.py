
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.dependencies.authorization import require_admin
from app.api.routers.ingestion import get_indexing_service
from app.services.indexing_service import IndexingService
from app.db.models import User

router = APIRouter(
    prefix="/admin/documents",
    tags=["Admin - Document Management"],
)

AdminUser = Annotated[User, Depends(require_admin)]


class AccessLevelUpdate(BaseModel):
    access_level: Literal["public", "hr"]


class DocumentInfo(BaseModel):
    document_id: str
    source: str | None = None
    access_level: str | None = None
    chunks_count: int
    content_hash: str | None = None


class DocumentManagementResponse(BaseModel):
    message: str
    document_id: str
    chunks_affected: int


@router.get("", response_model=list[DocumentInfo])
def list_documents(
    admin: AdminUser,
    service: IndexingService = Depends(get_indexing_service),
):
    return service.list_documents()


@router.patch(
    "/{document_id}/access",
    response_model=DocumentManagementResponse,
)
def update_document_access(
    document_id: str,
    request: AccessLevelUpdate,
    admin: AdminUser,
    service: IndexingService = Depends(get_indexing_service),
):
    updated_count = service.update_document_access_level(
        document_id,
        request.access_level,
    )

    if updated_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Indexed document not found",
        )

    return DocumentManagementResponse(
        message="Document access level updated successfully",
        document_id=document_id,
        chunks_affected=updated_count,
    )


@router.delete(
    "/{document_id}",
    response_model=DocumentManagementResponse,
)
def delete_document(
    document_id: str,
    admin: AdminUser,
    service: IndexingService = Depends(get_indexing_service),
):
    deleted_count = service.delete_document(document_id)

    if deleted_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Indexed document not found",
        )

    return DocumentManagementResponse(
        message="Document deleted successfully",
        document_id=document_id,
        chunks_affected=deleted_count,
    )
