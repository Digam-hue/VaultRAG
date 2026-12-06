
import pytest

from app.services.retrieval_service import RetrievalService
from app.services.rrf_service import RRFService

class FakeEmbeddingService:
    def __init__(self):
        self.received_questions = []
        

    def embed_query(self, question):
        self.received_questions.append(question)
        return [0.9, 0.1, 0.0]


class FakeVectorStore:
    def __init__(self):
        self.received_embedding = None
        self.received_top_k = None
        self.received_access_levels = None

    def similarity_search(
            self, 
            query_embedding, 
            top_k=5,
            allowed_access_levels=None,
        ):
        
        self.received_embedding = query_embedding
        self.received_top_k = top_k
        self.received_access_levels = allowed_access_levels

        return [
            {
                "page_content": "Employees receive 20 days of annual leave.",
                "metadata": {"source": "handbook.txt"},
                "distance": 0.08,
            }
        ]


def test_search_embeds_question_and_retrieves_chunks():
    embedding_service = FakeEmbeddingService()
    vector_store = FakeVectorStore()

    service = RetrievalService(embedding_service, vector_store)

    results = service.search("What is the leave policy?", top_k=3)

    assert embedding_service.received_questions == [
        "What is the leave policy?"
    ]
    assert vector_store.received_embedding == [0.9, 0.1, 0.0]
    assert vector_store.received_top_k == 3
    assert len(results) == 1
    assert "20 days" in results[0]["page_content"]


def test_search_rejects_blank_question():
    service = RetrievalService(
        FakeEmbeddingService(),
        FakeVectorStore(),
    )

    with pytest.raises(ValueError, match="Question cannot be empty"):
        service.search("   ")


def test_search_rejects_invalid_top_k():
    service = RetrievalService(
        FakeEmbeddingService(),
        FakeVectorStore(),
    )

    with pytest.raises(ValueError, match="top_k"):
        service.search("What is the leave policy?", top_k=0)
        

def test_search_passes_allowed_access_levels_to_vector_store():
    embedding_service = FakeEmbeddingService()
    vector_store = FakeVectorStore()

    service = RetrievalService(
        embedding_service,
        vector_store,
    )

    service.search(
        "What is the HR leave policy?",
        top_k=3,
        allowed_access_levels=["public", "hr"],
    )

    assert vector_store.received_access_levels == [
        "public",
        "hr",
    ]
    

def test_keyword_search_uses_authorized_documents():
    embedding_service = FakeEmbeddingService()
    vector_store = FakeVectorStore()

    vector_store.get_documents = lambda allowed_access_levels=None: [
        {
            "page_content": "Employees receive 20 days of annual leave.",
            "metadata": {"source": "HR/leave_policy.txt"},
        }
    ]

    service = RetrievalService(embedding_service, vector_store)

    results = service.keyword_search(
        question="annual leave",
        allowed_access_levels=["public", "hr"],
    )

    assert len(results) == 1
    assert results[0]["metadata"]["source"] == "HR/leave_policy.txt"


def test_keyword_search_passes_access_levels():
    embedding_service = FakeEmbeddingService()
    vector_store = FakeVectorStore()

    received_permissions = {}

    def fake_get_documents(allowed_access_levels=None):
        received_permissions["levels"] = allowed_access_levels
        return []

    vector_store.get_documents = fake_get_documents

    service = RetrievalService(embedding_service, vector_store)

    service.keyword_search(
        question="leave policy",
        allowed_access_levels=["public"],
    )

    assert received_permissions["levels"] == ["public"]


def test_hybrid_search_returns_both_result_lists():
    embedding_service = FakeEmbeddingService()
    vector_store = FakeVectorStore()

    vector_store.get_documents = lambda allowed_access_levels=None: [
        {
            "page_content": "Employees receive 20 days of annual leave.",
            "metadata": {"source": "leave_policy.txt"},
        }
    ]

    service = RetrievalService(embedding_service, vector_store)

    results = service.hybrid_search(
        question="annual leave",
        top_k=3,
        allowed_access_levels=["public"],
    )

    assert "vector_results" in results
    assert "bm25_results" in results
    assert len(results["vector_results"]) == 1
    assert len(results["bm25_results"]) == 1



def test_hybrid_search_returns_rrf_fused_results():
    embedding_service = FakeEmbeddingService()
    vector_store = FakeVectorStore()

    vector_store.get_documents = lambda allowed_access_levels=None: [
        {
            "page_content": "Employees receive 20 days of annual leave.",
            "metadata": {
                "source": "leave_policy.txt",
                "document_id": "doc-1",
                "chunk_id": 1,
            },
        },
        {
            "page_content": "Employees can request leave through the portal.",
            "metadata": {
                "source": "leave_policy.txt",
                "document_id": "doc-1",
                "chunk_id": 2,
            },
        },
    ]

    service = RetrievalService(
        embedding_service,
        vector_store,
        rrf_service=RRFService(k=60),
    )

    results = service.hybrid_search(
        question="annual leave",
        top_k=3,
        allowed_access_levels=["public"],
    )

    assert len(results["vector_results"]) == 1
    assert len(results["bm25_results"]) >= 1
    assert len(results["fused_results"]) >= 1

    assert all(
        "rrf_score" in document
        for document in results["fused_results"]
    )
