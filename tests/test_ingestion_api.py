
from fastapi.testclient import TestClient

from app.main import app
from app.api.routers.ingestion import get_indexing_service


class FakeIndexingService:
    def __init__(self):
        self.received_access_level = None

    def index_file(
        self,
        file_path,
        access_level="public",
    ):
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


def test_index_endpoint_success():
    app.dependency_overrides[get_indexing_service] = (
        lambda: FakeIndexingService()
    )

    response = client.post(
        "/ingestion/index",
        json={"filename": "handbook.txt"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["source"] == "handbook.txt"
    assert data["document_id"] == "test-doc-1"
    assert data["chunks_indexed"] == 3


def test_index_endpoint_rejects_directory_path():
    response = client.post(
        "/ingestion/index",
        json={"filename": "../secret.txt"},
    )

    assert response.status_code == 400


def test_index_endpoint_rejects_missing_filename():
    response = client.post(
        "/ingestion/index",
        json={},
    )

    assert response.status_code == 422
    
def test_index_endpoint_passes_access_level():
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

def test_index_endpoint_rejects_blank_access_level():
    response = client.post(
        "/ingestion/index",
        json={
            "filename": "handbook.txt",
            "access_level": "   ",
        },
    )

    assert response.status_code == 422