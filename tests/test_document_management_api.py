
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app
from app.api.authentication import get_current_user
from app.api.routers.ingestion import get_indexing_service


class FakeDocumentService:
    def __init__(self):
        self.documents = [
            {
                "document_id": "internal-doc-1",
                "source": "HR/policy.txt",
                "access_level": "hr",
                "chunks_count": 3,
                "content_hash": "hash1",
            },
            {
                "document_id": "internal-doc-2",
                "source": "Finance/policy.txt",
                "access_level": "public",
                "chunks_count": 2,
                "content_hash": "hash2",
            },
        ]

        self.updated = None
        self.deleted = None

    def list_documents(self):
        return self.documents

    def update_document_access_level_by_source(
        self,
        source,
        access_level,
    ):
        self.updated = (source, access_level)

        if source == "HR/policy.txt":
            return 3

        return 0

    def delete_document_by_source(self, source):
        self.deleted = source

        if source == "HR/policy.txt":
            return 3

        return 0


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
    assert len(response.json()) == 2

    sources = {
        item["source"]
        for item in response.json()
    }

    assert sources == {
        "HR/policy.txt",
        "Finance/policy.txt",
    }

    # Internal IDs should not be exposed in the admin response.
    assert "document_id" not in response.json()[0]


def test_non_admin_cannot_update_access():
    authenticate_as("hr")
    setup_service()

    response = client.patch(
        "/admin/documents/access",
        json={
            "source": "HR/policy.txt",
            "access_level": "public",
        },
    )

    assert response.status_code == 403


def test_admin_can_update_access_using_relative_source():
    authenticate_as("admin")
    service = setup_service()

    response = client.patch(
        "/admin/documents/access",
        json={
            "source": "HR/policy.txt",
            "access_level": "public",
        },
    )

    assert response.status_code == 200
    assert response.json()["chunks_affected"] == 3
    assert response.json()["source"] == "HR/policy.txt"

    assert service.updated == (
        "HR/policy.txt",
        "public",
    )


def test_same_filename_in_different_folders_is_distinct():
    authenticate_as("admin")
    service = setup_service()

    response = client.patch(
        "/admin/documents/access",
        json={
            "source": "Finance/policy.txt",
            "access_level": "hr",
        },
    )

    assert response.status_code == 404
    assert service.updated == (
        "Finance/policy.txt",
        "hr",
    )


def test_update_rejects_invalid_access_level():
    authenticate_as("admin")
    setup_service()

    response = client.patch(
        "/admin/documents/access",
        json={
            "source": "HR/policy.txt",
            "access_level": "finance",
        },
    )

    assert response.status_code == 422


def test_update_rejects_parent_directory_traversal():
    authenticate_as("admin")
    setup_service()

    response = client.patch(
        "/admin/documents/access",
        json={
            "source": "../../.env",
            "access_level": "public",
        },
    )

    assert response.status_code == 422


def test_update_unknown_document_returns_404():
    authenticate_as("admin")
    setup_service()

    response = client.patch(
        "/admin/documents/access",
        json={
            "source": "Missing/file.txt",
            "access_level": "public",
        },
    )

    assert response.status_code == 404


def test_non_admin_cannot_delete_document():
    authenticate_as("public")
    setup_service()

    response = client.delete(
        "/admin/documents",
        params={"source": "HR/policy.txt"},
    )

    assert response.status_code == 403


def test_admin_can_delete_document_by_relative_source():
    authenticate_as("admin")
    service = setup_service()

    response = client.delete(
        "/admin/documents",
        params={"source": "HR/policy.txt"},
    )

    assert response.status_code == 200
    assert response.json()["chunks_affected"] == 3
    assert response.json()["source"] == "HR/policy.txt"

    assert service.deleted == "HR/policy.txt"


def test_delete_unknown_document_returns_404():
    authenticate_as("admin")
    setup_service()

    response = client.delete(
        "/admin/documents",
        params={"source": "Missing/file.txt"},
    )

    assert response.status_code == 404


def test_delete_rejects_parent_directory_traversal():
    authenticate_as("admin")
    setup_service()

    response = client.delete(
        "/admin/documents",
        params={"source": "../../.env"},
    )

    assert response.status_code == 400
