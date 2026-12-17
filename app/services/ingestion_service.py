
import hashlib
from pathlib import Path

from app.core.config import IngestionConfig
from app.ingestion.chunker import chunk_sections
from app.ingestion.document_builder import (
    create_documents,
    sha256_text,
)
from app.ingestion.loader import load_document
from app.ingestion.models import Document


class IngestionService:
    def __init__(
        self,
        documents_dir: Path,
        config: IngestionConfig | None = None,
    ) -> None:

        self.documents_dir = documents_dir.resolve()
        self.config = config or IngestionConfig()

    def ingest_file(
        self,
        file_path: Path,
        access_level: str = "public",
    ) -> list[Document]:

        path = file_path.resolve()

        # Prevent paths outside the configured knowledge directory.
        if not path.is_relative_to(self.documents_dir):
            raise ValueError(
                "File must be inside the documents directory"
            )

        if not path.is_file():
            raise FileNotFoundError(
                f"Document not found: {path.name}"
            )

        sections = load_document(path)

        if not sections:
            raise ValueError(
                "Document contains no extractable text"
            )

        source = path.relative_to(
            self.documents_dir
        ).as_posix()

        file_type = path.suffix.lower().lstrip(".")

        # Hash the complete extracted text, preserving section order.
        full_text = "\n\n".join(
            section.text
            for section in sections
        )

        document_id = hashlib.sha256(
            source.encode("utf-8")
        ).hexdigest()

        content_hash = sha256_text(full_text)

        chunks = chunk_sections(
            sections=sections,
            chunk_size=self.config.chunk_size,
            overlap=self.config.chunk_overlap,
        )

        return create_documents(
            chunks=chunks,
            source=source,
            document_id=document_id,
            content_hash=content_hash,
            file_type=file_type,
            access_level=access_level,
        )
