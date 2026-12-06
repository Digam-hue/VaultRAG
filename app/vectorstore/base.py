
from typing import Protocol, Sequence

from app.embeddings.base import EmbeddingVector
from app.ingestion.models import Document


class VectorStore(Protocol):
    """Contract for storing and searching embedded documents."""

    def add_documents(
        self,
        documents: Sequence[Document],
        embeddings: Sequence[EmbeddingVector],
    ) -> None:
        ...

    def delete_document(self, document_id: str) -> int:
        ...

    def list_documents(self) -> list[dict]:
        ...

    def update_document_access_level(
        self,
        document_id: str,
        access_level: str,
    ) -> int:
        ...

    def similarity_search(
        self,
        query_embedding: EmbeddingVector,
        top_k: int = 5,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> list[dict]:
        ...
    def get_documents(
    self,
    allowed_access_levels: Sequence[str] | None = None,
    ) -> list[dict]:
        ...