from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app
from app.api.authentication import get_current_user
from app.api.routers.ingestion import get_indexing_service


class FakeIndexingService:
    def __init__(self):
        self.received_access_level = None

    def index_file(self, file_path, access_level="public"):
        self.received_access_level = access_level

        return {
            "source": file_path.name,
            "document_id": "test-doc-1",
            "chunks_indexed": 3,
        }


client = TestClient(app)


def setup_function():
    app.dependency_overrides.clear()


def teardown_function():
    app.dependency_overrides.clear()


def authenticate_as(role: str):
    user = SimpleNamespace(
        id=1,
        username="test_user",
        role=role,
        is_active=True,
    )

    app.dependency_overrides[get_current_user] = lambda: user


def test_index_endpoint_requires_authentication():
    response = client.post(
        "/ingestion/index",
        json={
            "filename": "hr_policy.txt",
            "access_level": "hr",
        },
    )

    assert response.status_code == 401


def test_public_user_cannot_index_documents():
    authenticate_as("public")

    response = client.post(
        "/ingestion/index",
        json={
            "filename": "handbook.txt",
            "access_level": "public",
        },
    )

    assert response.status_code == 403


def test_hr_user_can_index_hr_document():
    authenticate_as("hr")

    fake_service = FakeIndexingService()
    app.dependency_overrides[get_indexing_service] = (
        lambda: fake_service
    )

    response = client.post(
        "/ingestion/index",
        json={
            "filename": "hr_policy.txt",
            "access_level": "hr",
        },
    )

    assert response.status_code == 200
    assert fake_service.received_access_level == "hr"


def test_hr_user_cannot_index_public_document():
    authenticate_as("hr")

    response = client.post(
        "/ingestion/index",
        json={
            "filename": "handbook.txt",
            "access_level": "public",
        },
    )

    assert response.status_code == 403


def test_admin_can_index_public_document():
    authenticate_as("admin")

    fake_service = FakeIndexingService()
    app.dependency_overrides[get_indexing_service] = (
        lambda: fake_service
    )

    response = client.post(
        "/ingestion/index",
        json={
            "filename": "handbook.txt",
            "access_level": "public",
        },
    )

    assert response.status_code == 200
    assert fake_service.received_access_level == "public"


def test_admin_can_index_hr_document():
    authenticate_as("admin")

    fake_service = FakeIndexingService()
    app.dependency_overrides[get_indexing_service] = (
        lambda: fake_service
    )

    response = client.post(
        "/ingestion/index",
        json={
            "filename": "hr_policy.txt",
            "access_level": "hr",
        },
    )

    assert response.status_code == 200
    assert fake_service.received_access_level == "hr"


def test_index_endpoint_rejects_directory_path():
    authenticate_as("hr")

    response = client.post(
        "/ingestion/index",
        json={"filename": "../secret.txt", "access_level": "hr"},
    )

    assert response.status_code == 400


def test_index_endpoint_rejects_missing_filename():
    authenticate_as("hr")

    response = client.post(
        "/ingestion/index",
        json={"access_level": "hr"},
    )

    assert response.status_code == 422


def test_index_endpoint_rejects_unknown_access_level():
    authenticate_as("admin")

    response = client.post(
        "/ingestion/index",
        json={
            "filename": "handbook.txt",
            "access_level": "finance",
        },
    )

    assert response.status_code == 422