
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app
from app.api.authentication import get_current_user
from app.api.routers.ingestion import get_indexing_service


class FakeDocumentService:
    def __init__(self):
        self.documents = [
            {
                "document_id": "doc1",
                "source": "policy.txt",
                "access_level": "public",
                "chunks_count": 3,
                "content_hash": "hash1",
            }
        ]

        self.updated = None
        self.deleted = None

    def list_documents(self):
        return self.documents

    def update_document_access_level(
        self, document_id, access_level
    ):
        self.updated = (document_id, access_level)
        return 3 if document_id == "doc1" else 0

    def delete_document(self, document_id):
        self.deleted = document_id
        return 3 if document_id == "doc1" else 0


client = TestClient(app)


def setup_function():
    app.dependency_overrides.clear()


def teardown_function():
    app.dependency_overrides.clear()


def authenticate_as(role):
    user = SimpleNamespace(
        id=1,
        username="test_user",
        role=role,
        is_active=True,
    )

    app.dependency_overrides[get_current_user] = lambda: user


def setup_service():
    service = FakeDocumentService()

    app.dependency_overrides[get_indexing_service] = (
        lambda: service
    )

    return service


def test_document_management_requires_authentication():
    response = client.get("/admin/documents")

    assert response.status_code == 401


def test_public_user_cannot_list_documents():
    authenticate_as("public")

    response = client.get("/admin/documents")

    assert response.status_code == 403


def test_hr_user_cannot_list_documents():
    authenticate_as("hr")

    response = client.get("/admin/documents")

    assert response.status_code == 403


def test_admin_can_list_documents():
    authenticate_as("admin")
    setup_service()

    response = client.get("/admin/documents")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["document_id"] == "doc1"


def test_non_admin_cannot_update_access():
    authenticate_as("hr")
    setup_service()

    response = client.patch(
        "/admin/documents/doc1/access",
        json={"access_level": "public"},
    )

    assert response.status_code == 403


def test_admin_can_update_access():
    authenticate_as("admin")
    service = setup_service()

    response = client.patch(
        "/admin/documents/doc1/access",
        json={"access_level": "hr"},
    )

    assert response.status_code == 200
    assert response.json()["chunks_affected"] == 3
    assert service.updated == ("doc1", "hr")


def test_update_rejects_invalid_access_level():
    authenticate_as("admin")
    setup_service()

    response = client.patch(
        "/admin/documents/doc1/access",
        json={"access_level": "finance"},
    )

    assert response.status_code == 422


def test_update_unknown_document_returns_404():
    authenticate_as("admin")
    setup_service()

    response = client.patch(
        "/admin/documents/missing/access",
        json={"access_level": "public"},
    )

    assert response.status_code == 404


def test_non_admin_cannot_delete_document():
    authenticate_as("public")
    setup_service()

    response = client.delete("/admin/documents/doc1")

    assert response.status_code == 403


def test_admin_can_delete_document():
    authenticate_as("admin")
    service = setup_service()

    response = client.delete("/admin/documents/doc1")

    assert response.status_code == 200
    assert response.json()["chunks_affected"] == 3
    assert service.deleted == "doc1"


def test_delete_unknown_document_returns_404():
    authenticate_as("admin")
    setup_service()

    response = client.delete("/admin/documents/missing")

    assert response.status_code == 404
