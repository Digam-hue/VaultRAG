from pathlib import Path

from app.services.embedding_service import EmbeddingService
from app.services.ingestion_service import IngestionService
from app.vectorstore.base import VectorStore


class IndexingService:
    """Ingest documents, generate embeddings, and store searchable chunks."""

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

        # Replace any previously indexed version of this document.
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
        """List indexed documents."""
        return self.vector_store.list_documents()

    def update_document_access_level(
        self,
        document_id: str,
        access_level: str,
    ) -> int:
        """Update access level without regenerating embeddings."""
        return self.vector_store.update_document_access_level(
            document_id,
            access_level,
        )

    def delete_document(self, document_id: str) -> int:
        """Delete a document and all its chunks."""
        return self.vector_store.delete_document(document_id)
