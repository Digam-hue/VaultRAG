from fastapi.testclient import TestClient

from app.main import app
from app.api.authentication import get_current_user
from app.api.routers.embeddings import get_embedding_service


class FakeEmbeddingProvider:
    model = "fake-model"


class FakeEmbeddingService:
    provider = FakeEmbeddingProvider()

    def embed_query(self, text):
        return [0.1, 0.2, 0.3, 0.4]


client = TestClient(app)


def setup_function():
    app.dependency_overrides.clear()


def teardown_function():
    app.dependency_overrides.clear()


def authenticate_as(role="public"):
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


def test_embedding_endpoint_requires_authentication():
    response = client.post(
        "/embeddings/query",
        json={"text": "What is machine learning?"},
    )

    assert response.status_code == 401


def test_authenticated_user_can_generate_embedding():
    authenticate_as("public")

    app.dependency_overrides[get_embedding_service] = (
        lambda: FakeEmbeddingService()
    )

    response = client.post(
        "/embeddings/query",
        json={"text": "What is machine learning?"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["model"] == "fake-model"
    assert data["dimensions"] == 4
    assert len(data["embedding"]) == 4


def test_embedding_endpoint_rejects_blank_text():
    authenticate_as("public")

    response = client.post(
        "/embeddings/query",
        json={"text": "   "},
    )

    assert response.status_code == 422