
from pathlib import Path

from app.services.embedding_service import EmbeddingService
from app.services.ingestion_service import IngestionService
from app.vectorstore.base import VectorStore
from app.core.document_paths import validate_document_source
from uuid import uuid4
from app.core.document_paths import resolve_document_path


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
        """
        Permanently delete one indexed document and its original file.

        The original file is temporarily quarantined so it can be
        restored if Chroma deletion fails.
        """
        source = validate_document_source(source)

        # Resolve the exact document using its complete relative path.
        document_id = self.vector_store.get_document_id_by_source(source)

        if document_id is None:
            return 0

        documents_dir = self.ingestion_service.documents_dir.resolve()

        # Reject symlinks in any component of the requested path.
        candidate = documents_dir

        for part in source.split("/"):
            candidate = candidate / part

            if candidate.is_symlink():
                raise ValueError(
                    "Document paths containing symlinks cannot be deleted"
                )

        file_path = resolve_document_path(documents_dir, source)

        if file_path.exists() and not file_path.is_file():
            raise ValueError("The document path is not a file")

        quarantine_path = None

        # Move the original file temporarily, on the same filesystem.
        if file_path.is_file():
            quarantine_path = file_path.with_name(
                f".{file_path.name}.{uuid4().hex}.deleting"
            )

            file_path.replace(quarantine_path)

        try:
            deleted_count = self.vector_store.delete_document(document_id)

        except Exception:
            # Chroma deletion failed: attempt to restore the original file.
            if quarantine_path is not None and quarantine_path.exists():
                try:
                    quarantine_path.replace(file_path)
                except OSError as restore_error:
                    raise RuntimeError(
                        "Chroma deletion failed and the original file "
                        "could not be restored from quarantine."
                    ) from restore_error

            raise

        # No chunks were deleted. Restore the original file, if present.
        if deleted_count == 0:
            if quarantine_path is not None and quarantine_path.exists():
                quarantine_path.replace(file_path)

            return 0

        # Chroma deletion succeeded. Permanently remove the quarantined file.
        if quarantine_path is not None:
            try:
                quarantine_path.unlink()

            except OSError as cleanup_error:
                # Preserve the original file if permanent cleanup fails.
                try:
                    quarantine_path.replace(file_path)
                except OSError as restore_error:
                    raise RuntimeError(
                        "Chunks were deleted, but the original file "
                        "could not be removed or restored."
                    ) from restore_error

                raise RuntimeError(
                    "Indexed chunks were deleted, but the original file "
                    "could not be permanently removed. The original file "
                    "was restored and must be re-indexed if needed."
                ) from cleanup_error

        return deleted_count