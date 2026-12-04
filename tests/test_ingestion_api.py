
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app
from app.api.authentication import get_current_user
from app.api.routers.ingestion import get_indexing_service


class FakeIndexingService:
    def __init__(self):
        self.received_access_level = None
        self.received_file_path = None

    def index_file(self, file_path, access_level="public"):
        self.received_access_level = access_level
        self.received_file_path = file_path

        return {
            "source": file_path.as_posix(),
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


def setup_documents(tmp_path, monkeypatch):
    """Create test documents inside a temporary documents directory."""

    documents_dir = tmp_path / "documents"

    hr_dir = documents_dir / "HR"
    public_dir = documents_dir / "Public"

    hr_dir.mkdir(parents=True)
    public_dir.mkdir(parents=True)

    (hr_dir / "hr_policy.txt").write_text("HR policy")
    (public_dir / "handbook.txt").write_text("Public handbook")

    monkeypatch.setenv(
        "DOCUMENTS_DIR",
        str(documents_dir),
    )

    return documents_dir


def setup_fake_service():
    service = FakeIndexingService()

    app.dependency_overrides[get_indexing_service] = (
        lambda: service
    )

    return service


def test_index_endpoint_requires_authentication():
    response = client.post(
        "/ingestion/index",
        json={
            "source": "HR/hr_policy.txt",
            "access_level": "hr",
        },
    )

    assert response.status_code == 401


def test_public_user_cannot_index_documents():
    authenticate_as("public")

    response = client.post(
        "/ingestion/index",
        json={
            "source": "Public/handbook.txt",
            "access_level": "public",
        },
    )

    assert response.status_code == 403


def test_hr_user_can_index_hr_document(tmp_path, monkeypatch):
    documents_dir = setup_documents(tmp_path, monkeypatch)

    authenticate_as("hr")
    fake_service = setup_fake_service()

    response = client.post(
        "/ingestion/index",
        json={
            "source": "HR/hr_policy.txt",
            "access_level": "hr",
        },
    )

    assert response.status_code == 200
    assert fake_service.received_access_level == "hr"

    assert fake_service.received_file_path == (
        documents_dir / "HR" / "hr_policy.txt"
    )


def test_hr_user_cannot_index_public_document():
    authenticate_as("hr")

    response = client.post(
        "/ingestion/index",
        json={
            "source": "Public/handbook.txt",
            "access_level": "public",
        },
    )

    assert response.status_code == 403


def test_admin_can_index_public_document(tmp_path, monkeypatch):
    documents_dir = setup_documents(tmp_path, monkeypatch)

    authenticate_as("admin")
    fake_service = setup_fake_service()

    response = client.post(
        "/ingestion/index",
        json={
            "source": "Public/handbook.txt",
            "access_level": "public",
        },
    )

    assert response.status_code == 200
    assert fake_service.received_access_level == "public"

    assert fake_service.received_file_path == (
        documents_dir / "Public" / "handbook.txt"
    )


def test_admin_can_index_hr_document(tmp_path, monkeypatch):
    documents_dir = setup_documents(tmp_path, monkeypatch)

    authenticate_as("admin")
    fake_service = setup_fake_service()

    response = client.post(
        "/ingestion/index",
        json={
            "source": "HR/hr_policy.txt",
            "access_level": "hr",
        },
    )

    assert response.status_code == 200
    assert fake_service.received_access_level == "hr"

    assert fake_service.received_file_path == (
        documents_dir / "HR" / "hr_policy.txt"
    )


def test_index_endpoint_rejects_directory_path():
    authenticate_as("hr")

    response = client.post(
        "/ingestion/index",
        json={
            "source": "../secret.txt",
            "access_level": "hr",
        },
    )

    # Pydantic rejects invalid source before the route executes.
    assert response.status_code == 422


def test_index_endpoint_rejects_missing_source():
    authenticate_as("hr")

    response = client.post(
        "/ingestion/index",
        json={
            "access_level": "hr",
        },
    )

    assert response.status_code == 422


def test_index_endpoint_rejects_unknown_access_level():
    authenticate_as("admin")

    response = client.post(
        "/ingestion/index",
        json={
            "source": "Public/handbook.txt",
            "access_level": "finance",
        },
    )

    assert response.status_code == 422


def test_index_endpoint_rejects_missing_file(tmp_path, monkeypatch):
    setup_documents(tmp_path, monkeypatch)

    authenticate_as("admin")
    setup_fake_service()

    response = client.post(
        "/ingestion/index",
        json={
            "source": "HR/missing.txt",
            "access_level": "hr",
        },
    )

    assert response.status_code == 404


def test_index_endpoint_accepts_nested_relative_path(tmp_path, monkeypatch):
    documents_dir = setup_documents(tmp_path, monkeypatch)

    authenticate_as("admin")
    fake_service = setup_fake_service()

    response = client.post(
        "/ingestion/index",
        json={
            "source": "HR/hr_policy.txt",
            "access_level": "hr",
        },
    )

    assert response.status_code == 200
    assert fake_service.received_file_path == (
        documents_dir / "HR" / "hr_policy.txt"
    )
