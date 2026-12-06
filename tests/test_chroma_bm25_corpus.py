
from app.ingestion.models import Document
from app.vectorstore.chroma_store import ChromaVectorStore


def add_test_documents(store):
    documents = [
        Document(
            page_content="Public employees receive annual leave.",
            metadata={
                "document_id": "doc-public",
                "chunk_id": 0,
                "source": "Public/leave.txt",
                "access_level": "public",
            },
        ),
        Document(
            page_content="HR employees receive additional leave.",
            metadata={
                "document_id": "doc-hr",
                "chunk_id": 0,
                "source": "HR/leave.txt",
                "access_level": "hr",
            },
        ),
    ]

    embeddings = [
        [0.1, 0.2, 0.3],
        [0.4, 0.5, 0.6],
    ]

    store.add_documents(documents, embeddings)


def test_get_documents_returns_all_chunks(tmp_path):
    store = ChromaVectorStore(tmp_path)
    add_test_documents(store)

    results = store.get_documents()

    assert len(results) == 2


def test_get_documents_returns_only_public_chunks(tmp_path):
    store = ChromaVectorStore(tmp_path)
    add_test_documents(store)

    results = store.get_documents(
        allowed_access_levels=["public"]
    )

    assert len(results) == 1
    assert results[0]["metadata"]["access_level"] == "public"


def test_get_documents_returns_public_and_hr_chunks(tmp_path):
    store = ChromaVectorStore(tmp_path)
    add_test_documents(store)

    results = store.get_documents(
        allowed_access_levels=["public", "hr"]
    )

    assert len(results) == 2


def test_get_documents_with_empty_permissions_returns_empty(tmp_path):
    store = ChromaVectorStore(tmp_path)
    add_test_documents(store)

    results = store.get_documents(
        allowed_access_levels=[]
    )

    assert results == []
