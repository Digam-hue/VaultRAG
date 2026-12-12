from pathlib import Path

from app.core.config import IngestionConfig
from app.ingestion.models import Document
from app.services.indexing_service import IndexingService
from app.services.ingestion_service import IngestionService

class FakeIngestionService:
    def __init__(self):
        self.received_access_level = None
        
    def ingest_file(self, file_path: Path,access_level: str = "public",) -> list[Document]:
        self.received_access_level = access_level
        return [
            Document(
                page_content="Annual leave policy",
                metadata={
                    "source": file_path.name,
                    "document_id": "test-doc-1",
                    "content_hash": "hash-1",
                    "chunk_id": "0",
                    "chunk_count": 1,
                    "access_level": access_level,
                },
            )
        ]


class FakeEmbeddingService:
    def embed_documents(self, documents):
        return [[0.1, 0.2, 0.3] for _ in documents]


class FakeVectorStore:
    def __init__(self):
        self.deleted_document_ids = []
        self.documents = []
        self.embeddings = []

    def delete_document(self, document_id: str) -> None:
        self.deleted_document_ids.append(document_id)

    def add_documents(self, documents, embeddings) -> None:
        self.documents = list(documents)
        self.embeddings = list(embeddings)


def test_index_file_replaces_existing_document():
    ingestion_service = FakeIngestionService()
    embedding_service = FakeEmbeddingService()
    vector_store = FakeVectorStore()

    service = IndexingService(
        ingestion_service=ingestion_service,
        embedding_service=embedding_service,
        vector_store=vector_store,
    )

    result = service.index_file(Path("leave_policy.txt"))

    assert result == {
        "source": "leave_policy.txt",
        "document_id": "test-doc-1",
        "chunks_indexed": 1,
    }

    assert vector_store.deleted_document_ids == ["test-doc-1"]

    assert len(vector_store.documents) == 1
    assert len(vector_store.embeddings) == 1
    
    
    
def test_index_file_passes_access_level_to_ingestion():
    ingestion_service = FakeIngestionService()
    embedding_service = FakeEmbeddingService()
    vector_store = FakeVectorStore()

    service = IndexingService(
        ingestion_service=ingestion_service,
        embedding_service=embedding_service,
        vector_store=vector_store,
    )

    service.index_file(
        Path("hr_policy.txt"),
        access_level="hr",
    )

    assert ingestion_service.received_access_level == "hr"
    assert vector_store.documents[0].metadata["access_level"] == "hr"


def test_ingestion_uses_configured_chunk_size(tmp_path):
    documents_dir = tmp_path / "documents"
    documents_dir.mkdir()

    source = documents_dir / "policy.txt"
    content = (
        "Employees must follow the company leave policy. "
        "Managers are responsible for approving requests. "
    ) * 20
    source.write_text(content, encoding="utf-8")

    config = IngestionConfig(
        chunk_size=80,
        chunk_overlap=10,
    )

    service = IngestionService(
        documents_dir=documents_dir,
        config=config,
    )

    documents = service.ingest_file(source)

    assert len(documents) > 1
    assert all(len(doc.page_content) <= 80 for doc in documents)

    assert all(
        doc.metadata["chunk_count"] == len(documents)
        for doc in documents
    )


def test_ingestion_preserves_nested_source_with_recursive_chunks(tmp_path):
    documents_dir = tmp_path / "documents"
    hr_dir = documents_dir / "HR"
    hr_dir.mkdir(parents=True)

    source = hr_dir / "leave_policy.txt"
    source.write_text(
        (
            "Employees receive annual leave according to company policy. "
            "Managers must approve leave requests before employees take leave. "
        ) * 15,
        encoding="utf-8",
    )

    service = IngestionService(
        documents_dir=documents_dir,
        config=IngestionConfig(
            chunk_size=80,
            chunk_overlap=10,
        ),
    )

    documents = service.ingest_file(source)

    assert len(documents) > 1
    assert all(
        doc.metadata["source"] == "HR/leave_policy.txt"
        for doc in documents
    )
    assert [
        doc.metadata["chunk_id"] for doc in documents
    ] == list(range(len(documents)))
