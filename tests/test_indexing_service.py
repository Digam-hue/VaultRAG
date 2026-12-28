from pathlib import Path

from app.core.config import IngestionConfig
from app.ingestion.models import Document
from app.services.indexing_service import IndexingService
from app.services.ingestion_service import IngestionService
from types import SimpleNamespace

import pytest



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

class FakeDeletionVectorStore:
    def __init__(
        self,
        document_id="doc-123",
        deleted_count=3,
        raise_on_delete=False,
    ):
        self.document_id = document_id
        self.deleted_count = deleted_count
        self.raise_on_delete = raise_on_delete
        self.deleted_ids = []

    def get_document_id_by_source(self, source):
        return self.document_id

    def delete_document(self, document_id):
        if self.raise_on_delete:
            raise RuntimeError("Chroma deletion failed")

        self.deleted_ids.append(document_id)
        return self.deleted_count


def create_deletion_service(documents_dir, vector_store):
    return IndexingService(
        ingestion_service=SimpleNamespace(
            documents_dir=documents_dir,
        ),
        embedding_service=object(),
        vector_store=vector_store,
    )


def test_delete_document_removes_original_file_and_chroma_chunks(tmp_path):
    document_path = tmp_path / "HR" / "policy.txt"
    document_path.parent.mkdir(parents=True)
    document_path.write_text("Annual leave policy")

    vector_store = FakeDeletionVectorStore()

    service = create_deletion_service(tmp_path, vector_store)

    deleted_count = service.delete_document_by_source(
        "HR/policy.txt"
    )

    assert deleted_count == 3
    assert not document_path.exists()
    assert vector_store.deleted_ids == ["doc-123"]


def test_delete_document_restores_file_when_chroma_deletion_fails(
    tmp_path,
):
    document_path = tmp_path / "HR" / "policy.txt"
    document_path.parent.mkdir(parents=True)
    document_path.write_text("Annual leave policy")

    vector_store = FakeDeletionVectorStore(
        raise_on_delete=True,
    )

    service = create_deletion_service(tmp_path, vector_store)

    with pytest.raises(
        RuntimeError,
        match="Chroma deletion failed",
    ):
        service.delete_document_by_source("HR/policy.txt")

    assert document_path.is_file()
    assert document_path.read_text() == "Annual leave policy"


def test_delete_unknown_document_does_not_remove_original_file(
    tmp_path,
):
    document_path = tmp_path / "HR" / "policy.txt"
    document_path.parent.mkdir(parents=True)
    document_path.write_text("Annual leave policy")

    vector_store = FakeDeletionVectorStore(
        document_id=None,
    )

    service = create_deletion_service(tmp_path, vector_store)

    deleted_count = service.delete_document_by_source(
        "HR/policy.txt"
    )

    assert deleted_count == 0
    assert document_path.is_file()
    assert vector_store.deleted_ids == []


def test_delete_document_rejects_symlink(tmp_path):
    documents_dir = tmp_path / "documents"
    documents_dir.mkdir()

    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("Do not delete")

    hr_dir = documents_dir / "HR"
    hr_dir.mkdir()

    link_path = hr_dir / "policy.txt"
    link_path.symlink_to(outside_file)

    vector_store = FakeDeletionVectorStore()
    service = create_deletion_service(documents_dir, vector_store)

    with pytest.raises(ValueError, match="symlinks"):
        service.delete_document_by_source("HR/policy.txt")

    assert outside_file.exists()
    assert link_path.is_symlink()
    assert vector_store.deleted_ids == []
    
    