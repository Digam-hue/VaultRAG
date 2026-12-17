from pathlib import Path

from app.ingestion.models import Document
from app.vectorstore.chroma_store import ChromaVectorStore


def test_similarity_search_filters_by_access_level(tmp_path: Path):
    store = ChromaVectorStore(
        persist_directory=tmp_path,
        collection_name="test_permissions",
    )

    documents = [
        Document(
            page_content="Public workplace policy",
            metadata={
                "source": "public.txt",
                "document_id": "public-doc",
                "chunk_id": 0,
                "access_level": "public",
            },
        ),
        Document(
            page_content="Confidential HR salary policy",
            metadata={
                "source": "hr.txt",
                "document_id": "hr-doc",
                "chunk_id": 0,
                "access_level": "hr",
            },
        ),
        Document(
            page_content="Confidential management strategy",
            metadata={
                "source": "manager.txt",
                "document_id": "manager-doc",
                "chunk_id": 0,
                "access_level": "manager",
            },
        ),
    ]

    embeddings = [
        [1.0, 0.0, 0.0],
        [0.99, 0.01, 0.0],
        [0.98, 0.02, 0.0],
    ]

    store.add_documents(
        documents=documents,
        embeddings=embeddings,
    )

    results = store.similarity_search(
        query_embedding=[1.0, 0.0, 0.0],
        top_k=10,
        allowed_access_levels=["public", "hr"],
    )

    access_levels = {
        result["metadata"]["access_level"]
        for result in results
    }

    assert access_levels == {"public", "hr"}
    assert "manager" not in access_levels
    
    

def test_list_documents_groups_chunks(tmp_path):
    store = ChromaVectorStore(
        persist_directory=tmp_path,
        collection_name="list_documents_test",
    )

    documents = [
        Document(
            page_content="Public chunk 1",
            metadata={
                "document_id": "doc1",
                "chunk_id": 0,
                "source": "policy.txt",
                "access_level": "public",
            },
        ),
        Document(
            page_content="Public chunk 2",
            metadata={
                "document_id": "doc1",
                "chunk_id": 1,
                "source": "policy.txt",
                "access_level": "public",
            },
        ),
        Document(
            page_content="HR content",
            metadata={
                "document_id": "doc2",
                "chunk_id": 0,
                "source": "hr.txt",
                "access_level": "hr",
            },
        ),
    ]

    store.add_documents(
        documents,
        [[1.0, 0.0], [0.9, 0.1], [0.0, 1.0]],
    )

    result = store.list_documents()

    assert len(result) == 2

    doc1 = next(
        item for item in result
        if item["document_id"] == "doc1"
    )

    assert doc1["chunks_count"] == 2
    assert doc1["access_level"] == "public"


def test_update_document_access_level(tmp_path):
    store = ChromaVectorStore(
        persist_directory=tmp_path,
        collection_name="update_access_test",
    )

    documents = [
        Document(
            page_content="Chunk 1",
            metadata={
                "document_id": "doc1",
                "chunk_id": 0,
                "source": "policy.txt",
                "access_level": "hr",
            },
        ),
        Document(
            page_content="Chunk 2",
            metadata={
                "document_id": "doc1",
                "chunk_id": 1,
                "source": "policy.txt",
                "access_level": "hr",
            },
        ),
    ]

    store.add_documents(
        documents,
        [[1.0, 0.0], [0.9, 0.1]],
    )

    updated_count = store.update_document_access_level(
        "doc1",
        "public",
    )

    assert updated_count == 2

    result = store.collection.get(
        where={"document_id": "doc1"},
        include=["metadatas"],
    )

    assert all(
        metadata["access_level"] == "public"
        for metadata in result["metadatas"]
    )


def test_update_nonexistent_document_returns_zero(tmp_path):
    store = ChromaVectorStore(
        persist_directory=tmp_path,
        collection_name="missing_document_test",
    )

    assert store.update_document_access_level(
        "missing",
        "public",
    ) == 0


def test_get_document_id_by_source(tmp_path):
    store = ChromaVectorStore(
        persist_directory=tmp_path,
        collection_name="source_lookup_test",
    )

    documents = [
        Document(
            page_content="HR policy chunk 1",
            metadata={
                "document_id": "hr-doc",
                "chunk_id": 0,
                "source": "HR/policy.txt",
                "access_level": "hr",
            },
        ),
        Document(
            page_content="HR policy chunk 2",
            metadata={
                "document_id": "hr-doc",
                "chunk_id": 1,
                "source": "HR/policy.txt",
                "access_level": "hr",
            },
        ),
        Document(
            page_content="Finance policy",
            metadata={
                "document_id": "finance-doc",
                "chunk_id": 0,
                "source": "Finance/policy.txt",
                "access_level": "public",
            },
        ),
    ]

    store.add_documents(
        documents,
        [
            [1.0, 0.0],
            [0.9, 0.1],
            [0.0, 1.0],
        ],
    )

    assert (
        store.get_document_id_by_source("HR/policy.txt")
        == "hr-doc"
    )

    assert (
        store.get_document_id_by_source("Finance/policy.txt")
        == "finance-doc"
    )


def test_get_document_id_by_source_returns_none_for_missing(tmp_path):
    store = ChromaVectorStore(
        persist_directory=tmp_path,
        collection_name="missing_source_test",
    )

    assert (
        store.get_document_id_by_source("HR/missing.txt")
        is None
    )


def test_same_filename_in_different_folders_resolves_correctly(tmp_path):
    store = ChromaVectorStore(
        persist_directory=tmp_path,
        collection_name="duplicate_filename_test",
    )

    documents = [
        Document(
            page_content="HR policy",
            metadata={
                "document_id": "hr-doc",
                "chunk_id": 0,
                "source": "HR/policy.txt",
                "access_level": "hr",
            },
        ),
        Document(
            page_content="Finance policy",
            metadata={
                "document_id": "finance-doc",
                "chunk_id": 0,
                "source": "Finance/policy.txt",
                "access_level": "public",
            },
        ),
    ]

    store.add_documents(
        documents,
        [
            [1.0, 0.0],
            [0.0, 1.0],
        ],
    )

    assert (
        store.get_document_id_by_source("HR/policy.txt")
        == "hr-doc"
    )

    assert (
        store.get_document_id_by_source("Finance/policy.txt")
        == "finance-doc"
    )


def test_source_lookup_rejects_traversal(tmp_path):
    store = ChromaVectorStore(
        persist_directory=tmp_path,
        collection_name="invalid_source_test",
    )

    import pytest

    with pytest.raises(ValueError):
        store.get_document_id_by_source("../../.env")
from app.ingestion.models import Document

def test_chroma_preserves_source_location_metadata(tmp_path: Path):
    store = ChromaVectorStore(
        persist_directory=tmp_path,
        collection_name="metadata_preservation_test",
    )

    document = Document(
        page_content="Annual leave is 18 days.",
        metadata={
            "source": "HR/policy.pdf",
            "document_id": "pdf-doc-1",
            "content_hash": "hash-123",
            "file_type": "pdf",
            "chunk_id": 0,
            "chunk_count": 1,
            "access_level": "hr",
            "page_number": 4,
            "section_index": 3,
            "content_type": "page_text",
        },
    )

    store.add_documents(
        documents=[document],
        embeddings=[[0.1, 0.2, 0.3]],
    )

    result = store.collection.get(
        where={"document_id": "pdf-doc-1"},
        include=["documents", "metadatas"],
    )

    assert len(result["metadatas"]) == 1

    metadata = result["metadatas"][0]

    # Standardized document metadata
    assert metadata["source"] == "HR/policy.pdf"
    assert metadata["document_id"] == "pdf-doc-1"
    assert metadata["content_hash"] == "hash-123"
    assert metadata["file_type"] == "pdf"
    assert metadata["chunk_id"] == 0
    assert metadata["chunk_count"] == 1
    assert metadata["access_level"] == "hr"

    # Source-location metadata
    assert metadata["page_number"] == 4
    assert metadata["section_index"] == 3
    assert metadata["content_type"] == "page_text"

    # Original content must also be preserved
    assert result["documents"][0] == "Annual leave is 18 days."