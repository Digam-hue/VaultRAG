
import hashlib

from app.ingestion.models import Document


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def create_documents(
    chunks: list[str],
    source: str,
    document_id: str,
    content_hash: str,
    access_level: str = "public",
) -> list[Document]:

    if not source.strip():
        raise ValueError("source cannot be empty")

    if not access_level.strip():
        raise ValueError("access_level cannot be empty")

    non_empty_chunks = [
        chunk for chunk in chunks if chunk.strip()
    ]

    return [
        Document(
            page_content=chunk,
            metadata={
                "source": source,
                "document_id": document_id,
                "content_hash": content_hash,
                "chunk_id": index,
                "chunk_count": len(non_empty_chunks),
                "access_level": access_level,
            },
        )
        for index, chunk in enumerate(non_empty_chunks)
    ]
