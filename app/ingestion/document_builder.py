
import hashlib

from app.ingestion.models import Document


def sha256_text(text: str) -> str:
    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


def create_documents(
    chunks: list[tuple[str, dict]],
    source: str,
    document_id: str,
    content_hash: str,
    file_type: str,
    access_level: str = "public",
) -> list[Document]:

    if not source.strip():
        raise ValueError("source cannot be empty")

    if not document_id.strip():
        raise ValueError("document_id cannot be empty")

    if not content_hash.strip():
        raise ValueError("content_hash cannot be empty")

    if not file_type.strip():
        raise ValueError("file_type cannot be empty")

    if not access_level.strip():
        raise ValueError("access_level cannot be empty")

    valid_chunks = [
        (text, metadata)
        for text, metadata in chunks
        if text.strip()
    ]

    documents = []

    for index, (text, section_metadata) in enumerate(valid_chunks):
        metadata = {
            "source": source,
            "document_id": document_id,
            "content_hash": content_hash,
            "file_type": file_type,
            "chunk_id": index,
            "chunk_count": len(valid_chunks),
            "access_level": access_level,
            **section_metadata,
        }

        documents.append(
            Document(
                page_content=text,
                metadata=metadata,
            )
        )

    return documents
