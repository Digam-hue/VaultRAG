
from fastapi.testclient import TestClient

from app.main import app
from app.api.authentication import get_current_user
from app.api.routers.retrieval import get_retrieval_service


class FakeRetrievalService:
    def __init__(self):
        self.received_access_levels = None

    def search(self, question, top_k=5, allowed_access_levels=None):
        self.received_access_levels = allowed_access_levels

        return [
            {
                "page_content": "Employees receive 20 days of annual leave.",
                "metadata": {"source": "handbook.txt"},
                "distance": 0.08,
            }
        ]

    def hybrid_search(
        self,
        question,
        top_k=5,
        allowed_access_levels=None,
    ):
        self.received_access_levels = allowed_access_levels

        vector_results = [
            {
                "page_content": "Employees receive 20 days of annual leave.",
                "metadata": {"source": "HR/leave_policy.txt"},
                "distance": 0.08,
            }
        ]

        bm25_results = [
            {
                "page_content": "Employees receive 20 days of annual leave.",
                "metadata": {"source": "HR/leave_policy.txt"},
                "score": 1.25,
            }
        ]

        candidate_results = [
            {
                "page_content": "Employees receive 20 days of annual leave.",
                "metadata": {
                    "source": "HR/leave_policy.txt",
                    "document_id": "doc-1",
                    "chunk_id": 0,
                },
                "rrf_score": 0.032,
                "retrieval_methods": ["vector", "bm25"],
                "retrieval_ranks": {
                    "vector": 1,
                    "bm25": 1,
                },
                "retrieval_scores": {
                    "vector_distance": 0.08,
                    "bm25_score": 1.25,
                },
            },
            {
                "page_content": "Leave requests must be submitted through the portal.",
                "metadata": {
                    "source": "HR/leave_policy.txt",
                    "document_id": "doc-1",
                    "chunk_id": 1,
                },
                "rrf_score": 0.016,
                "retrieval_methods": ["bm25"],
                "retrieval_ranks": {
                    "bm25": 2,
                },
                "retrieval_scores": {
                    "bm25_score": 0.85,
                },
            },
        ]

        fused_results = [
            {
                **candidate_results[0],
                "rerank_score": 0.98,
                "rerank_rank": 1,
            }
        ]

        return {
            "vector_results": vector_results,
            "bm25_results": bm25_results,
            "candidate_results": candidate_results,
            "fused_results": fused_results,
            "reranked": True,
        }


client = TestClient(app)


def authenticate_as(role):
    user = type(
        "TestUser",
        (),
        {
            "id": 1,
            "username": "test_user",
            "role": role,
            "is_active": True,
        },
    )()

    app.dependency_overrides[get_current_user] = lambda: user


def setup_function():
    app.dependency_overrides.clear()


def teardown_function():
    app.dependency_overrides.clear()


def test_search_requires_authentication():
    response = client.post(
        "/retrieval/search",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 401


def test_search_uses_role_permissions():
    authenticate_as("hr")

    fake_service = FakeRetrievalService()
    app.dependency_overrides[get_retrieval_service] = (
        lambda: fake_service
    )

    response = client.post(
        "/retrieval/search",
        json={"question": "What is the leave policy?", "top_k": 3},
    )

    assert response.status_code == 200
    assert response.json()["result_count"] == 1
    assert fake_service.received_access_levels == ("public", "hr")


def test_public_search_receives_only_public_permission():
    authenticate_as("public")

    fake_service = FakeRetrievalService()
    app.dependency_overrides[get_retrieval_service] = (
        lambda: fake_service
    )

    response = client.post(
        "/retrieval/search",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 200
    assert fake_service.received_access_levels == ("public",)


def test_search_rejects_client_supplied_permissions():
    authenticate_as("public")

    response = client.post(
        "/retrieval/search",
        json={
            "question": "What is the leave policy?",
            "allowed_access_levels": ["public", "hr"],
        },
    )

    assert response.status_code == 422


def test_search_rejects_blank_question():
    authenticate_as("public")

    response = client.post(
        "/retrieval/search",
        json={"question": "   "},
    )

    assert response.status_code == 422


def test_search_rejects_invalid_top_k():
    authenticate_as("public")

    response = client.post(
        "/retrieval/search",
        json={"question": "What is the leave policy?", "top_k": 0},
    )

    assert response.status_code == 422


def test_search_rejects_missing_question():
    authenticate_as("public")

    response = client.post(
        "/retrieval/search",
        json={"top_k": 3},
    )

    assert response.status_code == 422


def test_hybrid_search_requires_authentication():
    response = client.post(
        "/retrieval/hybrid-search",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 401


def test_hybrid_search_uses_role_permissions():
    authenticate_as("hr")

    fake_service = FakeRetrievalService()

    app.dependency_overrides[get_retrieval_service] = (
        lambda: fake_service
    )

    response = client.post(
        "/retrieval/hybrid-search",
        json={
            "question": "What is the leave policy?",
            "top_k": 3,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["vector_result_count"] == 1
    assert data["bm25_result_count"] == 1
    assert data["candidate_result_count"] == 2
    assert data["fused_result_count"] == 1

    assert data["reranked"] is True

    assert "rrf_score" in data["candidate_results"][0]
    assert "rerank_score" in data["fused_results"][0]
    assert data["fused_results"][0]["rerank_rank"] == 1

    assert fake_service.received_access_levels == ("public", "hr")


def test_hybrid_search_rejects_client_permissions():
    authenticate_as("public")

    response = client.post(
        "/retrieval/hybrid-search",
        json={
            "question": "What is the leave policy?",
            "allowed_access_levels": ["public", "hr"],
        },
    )

    assert response.status_code == 422
def test_retrieval_api_does_not_accept_client_permissions():
    authenticate_as("public")
    response = client.post(
        "/retrieval/search",
        json={
            "question": "What is the leave policy?",
            "top_k": 5,
            "allowed_access_levels": ["public", "hr"],
        },
    )

    assert response.status_code == 422