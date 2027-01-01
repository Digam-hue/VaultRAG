
import pytest

from app.security.permissions import is_document_allowed
from app.services.retrieval_service import RetrievalService


PUBLIC_DOCUMENT = {
    "page_content": "Public company leave policy.",
    "metadata": {
        "source": "public/leave.txt",
        "document_id": "public-1",
        "chunk_id": 0,
        "access_level": "public",
    },
}

HR_DOCUMENT = {
    "page_content": "Confidential HR salary policy.",
    "metadata": {
        "source": "HR/salary.txt",
        "document_id": "hr-1",
        "chunk_id": 0,
        "access_level": "hr",
    },
}

MISSING_ACCESS_DOCUMENT = {
    "page_content": "Document with missing permissions.",
    "metadata": {
        "source": "unknown/document.txt",
        "document_id": "unknown-1",
        "chunk_id": 0,
    },
}

UNKNOWN_ACCESS_DOCUMENT = {
    "page_content": "Document with unknown permissions.",
    "metadata": {
        "source": "unknown/secret.txt",
        "document_id": "unknown-2",
        "chunk_id": 0,
        "access_level": "manager",
    },
}


class FakeEmbeddingService:

    def embed_query(self, question):
        return [0.1, 0.2, 0.3]


class FaultyVectorStore:
    """Intentionally ignores ACL filters to test defense in depth."""

    def __init__(self, documents):
        self.documents = documents
        self.received_permissions = []

    def similarity_search(
        self,
        query_embedding,
        top_k=5,
        allowed_access_levels=None,
    ):
        self.received_permissions.append(allowed_access_levels)
        return self.documents[:top_k]

    def get_documents(self, allowed_access_levels=None):
        self.received_permissions.append(allowed_access_levels)
        return self.documents


class FakeBM25Service:

    def __init__(self):
        self.received_documents = []

    def search(self, question, documents, top_k=5):
        self.received_documents = documents
        return documents[:top_k]


class FakeRRFService:

    def __init__(self):
        self.received_lists = None

    def fuse(self, result_lists, top_k=5):
        self.received_lists = result_lists

        combined = []
        seen = set()

        for documents in result_lists.values():
            for document in documents:
                key = document["metadata"]["document_id"]

                if key not in seen:
                    seen.add(key)
                    combined.append(document)

        return combined[:top_k]


class FakeReranker:

    def __init__(self):
        self.received_documents = None

    def rerank(self, question, documents, top_k=5):
        self.received_documents = documents
        return documents[:top_k]


def build_service(
    documents,
    reranker=None,
):
    vector_store = FaultyVectorStore(documents)
    bm25_service = FakeBM25Service()
    rrf_service = FakeRRFService()

    service = RetrievalService(
        embedding_service=FakeEmbeddingService(),
        vector_store=vector_store,
        bm25_service=bm25_service,
        rrf_service=rrf_service,
        reranking_service=reranker,
        rerank_candidate_k=10,
    )

    return service, vector_store, bm25_service, rrf_service


# --------------------------------------------------
# Permission helper tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "metadata, allowed, expected",
    [
        ({"access_level": "public"}, ["public"], True),
        ({"access_level": "hr"}, ["public"], False),
        ({"access_level": "hr"}, ["public", "hr"], True),
        ({"access_level": "manager"}, ["public"], False),
        ({}, ["public"], False),
        (None, ["public"], False),
        ({"access_level": ""}, ["public"], False),
        ({"access_level": "public"}, [], False),
        ({"access_level": "public"}, None, True),
        ({}, None, False),
    ],
)
def test_document_access_validation(
    metadata,
    allowed,
    expected,
):
    assert is_document_allowed(metadata, allowed) is expected


# --------------------------------------------------
# Vector search ACL tests
# --------------------------------------------------

def test_vector_search_blocks_unauthorized_document():
    service, _, _, _ = build_service(
        [PUBLIC_DOCUMENT, HR_DOCUMENT]
    )

    results = service.search(
        question="salary policy",
        allowed_access_levels=["public"],
    )

    assert len(results) == 1
    assert results[0]["metadata"]["access_level"] == "public"


def test_vector_search_blocks_missing_access_metadata():
    service, _, _, _ = build_service(
        [PUBLIC_DOCUMENT, MISSING_ACCESS_DOCUMENT]
    )

    results = service.search(
        question="company policy",
        allowed_access_levels=["public"],
    )

    assert len(results) == 1
    assert results[0] == PUBLIC_DOCUMENT


def test_vector_search_blocks_unknown_access_level():
    service, _, _, _ = build_service(
        [PUBLIC_DOCUMENT, UNKNOWN_ACCESS_DOCUMENT]
    )

    results = service.search(
        question="company policy",
        allowed_access_levels=["public"],
    )

    assert results == [PUBLIC_DOCUMENT]


# --------------------------------------------------
# BM25 ACL tests
# --------------------------------------------------

def test_bm25_receives_only_authorized_documents():
    service, _, bm25, _ = build_service(
        [
            PUBLIC_DOCUMENT,
            HR_DOCUMENT,
            MISSING_ACCESS_DOCUMENT,
        ]
    )

    results = service.keyword_search(
        question="company policy",
        allowed_access_levels=["public"],
    )

    assert bm25.received_documents == [PUBLIC_DOCUMENT]
    assert results == [PUBLIC_DOCUMENT]


def test_bm25_output_is_validated_again():
    class FaultyBM25:
        def search(self, question, documents, top_k=5):
            return [PUBLIC_DOCUMENT, HR_DOCUMENT]

    service, vector_store, _, _ = build_service(
        [PUBLIC_DOCUMENT, HR_DOCUMENT]
    )

    service.bm25_service = FaultyBM25()

    results = service.keyword_search(
        question="salary policy",
        allowed_access_levels=["public"],
    )

    assert results == [PUBLIC_DOCUMENT]


# --------------------------------------------------
# Hybrid retrieval ACL tests
# --------------------------------------------------

def test_hybrid_search_blocks_unauthorized_evidence():
    service, _, bm25, rrf = build_service(
        [PUBLIC_DOCUMENT, HR_DOCUMENT]
    )

    results = service.hybrid_search(
        question="salary policy",
        allowed_access_levels=["public"],
    )

    assert all(
        document["metadata"]["access_level"] == "public"
        for document in results["vector_results"]
    )

    assert all(
        document["metadata"]["access_level"] == "public"
        for document in results["bm25_results"]
    )

    assert all(
        document["metadata"]["access_level"] == "public"
        for document in results["candidate_results"]
    )

    assert all(
        document["metadata"]["access_level"] == "public"
        for document in results["fused_results"]
    )

    assert HR_DOCUMENT not in bm25.received_documents


def test_unauthorized_document_never_reaches_reranker():
    reranker = FakeReranker()

    service, _, _, _ = build_service(
        [PUBLIC_DOCUMENT, HR_DOCUMENT],
        reranker=reranker,
    )

    results = service.hybrid_search(
        question="salary policy",
        top_k=5,
        allowed_access_levels=["public"],
    )

    assert reranker.received_documents is not None

    assert all(
        document["metadata"]["access_level"] == "public"
        for document in reranker.received_documents
    )

    assert all(
        document["metadata"]["access_level"] == "public"
        for document in results["fused_results"]
    )


def test_empty_permissions_return_no_results():
    reranker = FakeReranker()

    service, vector_store, bm25, _ = build_service(
        [PUBLIC_DOCUMENT, HR_DOCUMENT],
        reranker=reranker,
    )

    results = service.hybrid_search(
        question="salary policy",
        allowed_access_levels=[],
    )

    assert results["vector_results"] == []
    assert results["bm25_results"] == []
    assert results["candidate_results"] == []
    assert results["fused_results"] == []

    # No storage query or reranking should occur.
    assert vector_store.received_permissions == []
    assert bm25.received_documents == []
    assert reranker.received_documents is None


def test_admin_unrestricted_retrieval_still_works():
    service, _, _, _ = build_service(
        [
            PUBLIC_DOCUMENT,
            HR_DOCUMENT,
            UNKNOWN_ACCESS_DOCUMENT,
        ]
    )

    results = service.search(
        question="company policy",
        allowed_access_levels=None,
    )

    assert len(results) == 3


def test_admin_still_cannot_retrieve_missing_access_metadata():
    service, _, _, _ = build_service(
        [PUBLIC_DOCUMENT, MISSING_ACCESS_DOCUMENT]
    )

    results = service.search(
        question="company policy",
        allowed_access_levels=None,
    )

    assert results == [PUBLIC_DOCUMENT]
