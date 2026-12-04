
from pathlib import Path

from app.services.embedding_service import EmbeddingService
from app.services.ingestion_service import IngestionService
from app.vectorstore.base import VectorStore
from app.core.document_paths import validate_document_source


class IndexingService:
    """Ingest documents, generate embeddings, and manage indexed documents."""

    def __init__(
        self,
        ingestion_service: IngestionService,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
    ) -> None:
        self.ingestion_service = ingestion_service
        self.embedding_service = embedding_service
        self.vector_store = vector_store

    def index_file(
        self,
        file_path: Path,
        access_level: str = "public",
    ) -> dict:

        documents = self.ingestion_service.ingest_file(
            file_path,
            access_level=access_level,
        )

        if not documents:
            raise ValueError("The document produced no searchable chunks")

        document_id = documents[0].metadata["document_id"]

        embeddings = self.embedding_service.embed_documents(documents)

        # Replace the old chunks for this same relative source.
        self.vector_store.delete_document(document_id)

        self.vector_store.add_documents(
            documents=documents,
            embeddings=embeddings,
        )

        return {
            "source": documents[0].metadata["source"],
            "document_id": document_id,
            "chunks_indexed": len(documents),
        }

    def list_documents(self) -> list[dict]:
        return self.vector_store.list_documents()

    def update_document_access_level_by_source(
        self,
        source: str,
        access_level: str,
    ) -> int:
        source = validate_document_source(source)

        document_id = self.vector_store.get_document_id_by_source(source)

        if document_id is None:
            return 0

        return self.vector_store.update_document_access_level(
            document_id,
            access_level,
        )

    def delete_document_by_source(self, source: str) -> int:
        source = validate_document_source(source)

        document_id = self.vector_store.get_document_id_by_source(source)

        if document_id is None:
            return 0

        return self.vector_store.delete_document(document_id)
