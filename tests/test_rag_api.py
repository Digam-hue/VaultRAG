import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.authentication import get_current_user
from app.api.routers.rag import get_rag_service


class FakeRAGService:
    def __init__(self):
        self.received_access_levels = None
        self.received_conversation_history = None

    def ask(
        self,
        question,
        top_k=5,
        allowed_access_levels=None,
        conversation_history=None,
    ):
        self.received_access_levels = allowed_access_levels
        self.received_conversation_history = conversation_history

        return {
            "question": question,
            "answer": "Employees receive 30 days of annual leave.",
            "sources": [
                {
                    "page_content": "Employees receive 30 days of annual leave.",
                    "metadata": {"source": "leave_policy.txt"},
                    "distance": 0.1,
                }
            ],
            "retrieval_counts": {
                "vector": 1,
                "bm25": 1,
                "combined": 1,
            },
            "citations": [],
            "rewritten_question": "...",
            "conversation_id": None,
            "verification": {
            "question_relevance": "relevant",
            "overall_verdict": "supported",
            "claims": [
                {
                    "claim": "Employees receive 30 days of annual leave.",
                    "verdict": "supported",
                    "evidence_ids": [1],
                }
            ],
        },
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


def test_rag_requires_authentication():
    response = client.post(
        "/rag/ask",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "role, expected_access",
    [
        ("public", ("public",)),
        ("hr", ("public", "hr")),
        ("admin", None),
    ],
)
def test_rag_uses_role_permissions(role, expected_access):
    authenticate_as(role)

    fake_service = FakeRAGService()
    app.dependency_overrides[get_rag_service] = lambda: fake_service

    response = client.post(
        "/rag/ask",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 200
    assert fake_service.received_access_levels == expected_access
    assert response.json()["retrieval_counts"]["combined"] == 1


def test_rag_rejects_client_supplied_permissions():
    authenticate_as("public")

    response = client.post(
        "/rag/ask",
        json={
            "question": "What is the HR leave policy?",
            "allowed_access_levels": ["public", "hr"],
        },
    )

    assert response.status_code == 422


@pytest.mark.parametrize("top_k", [0, 21])
def test_rag_rejects_invalid_top_k(top_k):
    authenticate_as("public")

    response = client.post(
        "/rag/ask",
        json={"question": "What is the leave policy?", "top_k": top_k},
    )

    assert response.status_code == 422


def test_rag_rejects_blank_question():
    authenticate_as("public")

    response = client.post(
        "/rag/ask",
        json={"question": "   "},
    )

    assert response.status_code in (400, 422)


def test_rag_maps_value_error_to_400():
    authenticate_as("public")

    class InvalidQuestionService:
        def ask(
            self,
            question,
            top_k=5,
            allowed_access_levels=None,
            conversation_history=None,
        ):
            raise ValueError("Question cannot be empty")

    app.dependency_overrides[get_rag_service] = (
        lambda: InvalidQuestionService()
    )

    response = client.post(
        "/rag/ask",
        json={"question": "Valid request"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Question cannot be empty"


def test_rag_hides_unexpected_error_details():
    authenticate_as("public")

    class BrokenRAGService:
        def ask(
            self,
            question,
            top_k=5,
            allowed_access_levels=None,
            conversation_history=None,
        ):
            raise RuntimeError("Internal database credentials leaked")

    app.dependency_overrides[get_rag_service] = (
        lambda: BrokenRAGService()
    )

    response = client.post(
        "/rag/ask",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "RAG generation failed. Check server logs."
    )
    assert "credentials" not in response.json()["detail"]


def test_rag_returns_safe_error_for_invalid_generated_output():
    authenticate_as("public")

    class InvalidOutputService:
        def ask(
            self,
            question,
            top_k=5,
            allowed_access_levels=None,
            conversation_history=None,
        ):
            from app.security.output_guardrails import (
                OutputGuardrailError,
            )

            raise OutputGuardrailError(
                "Internal generated-output validation detail"
            )

    app.dependency_overrides[get_rag_service] = (
        lambda: InvalidOutputService()
    )

    response = client.post(
        "/rag/ask",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "RAG generation failed. Check server logs."
    )
    assert "Internal generated-output" not in response.json()["detail"]


def test_rag_api_returns_safe_error_for_prompt_injection():
    from app.security.prompt_injection import (
        PromptInjectionDetectedError,
    )

    authenticate_as("public")

    class InjectionDetectedService:
        def ask(
            self,
            question,
            top_k=5,
            allowed_access_levels=None,
            conversation_history=None,
        ):
            raise PromptInjectionDetectedError("user_input")

    app.dependency_overrides[get_rag_service] = (
        lambda: InjectionDetectedService()
    )

    response = client.post(
        "/rag/ask",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Request was rejected by security checks."
    )


def test_rag_api_hides_retrieved_document_security_details():
    from app.security.prompt_injection import (
        PromptInjectionDetectedError,
    )

    authenticate_as("public")

    class MaliciousDocumentService:
        def ask(
            self,
            question,
            top_k=5,
            allowed_access_levels=None,
            conversation_history=None,
        ):
            raise PromptInjectionDetectedError(
                "retrieved_document"
            )

    app.dependency_overrides[get_rag_service] = (
        lambda: MaliciousDocumentService()
    )

    response = client.post(
        "/rag/ask",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Retrieved content failed security checks."
    )
    assert "HR/leave_policy.txt" not in response.text



def test_rag_api_returns_evidence_verification():
    authenticate_as("public")

    fake_service = FakeRAGService()
    app.dependency_overrides[get_rag_service] = lambda: fake_service

    response = client.post(
        "/rag/ask",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 200

    data = response.json()

    assert "verification" in data
    assert data["verification"]["question_relevance"] == "relevant"
    assert data["verification"]["overall_verdict"] == "supported"
    assert data["verification"]["claims"][0]["evidence_ids"] == [1]


def test_rag_api_returns_abstention_with_verification():
    authenticate_as("public")

    class AbstainingRAGService:
        def ask(
            self,
            question,
            top_k=5,
            allowed_access_levels=None,
            conversation_history=None,
        ):
            from app.services.evidence_verification_service import (
                ABSTENTION_ANSWER,
            )

            return {
                "question": question,
                "rewritten_question": question,
                "answer": ABSTENTION_ANSWER,
                "sources": [],
                "citations": [],
                "retrieval_counts": {
                    "vector": 0,
                    "bm25": 0,
                    "combined": 0,
                },
                "verification": {
                    "question_relevance": "relevant",
                    "overall_verdict": "insufficient_evidence",
                    "claims": [],
                },
            }

    app.dependency_overrides[get_rag_service] = (
        lambda: AbstainingRAGService()
    )

    response = client.post(
        "/rag/ask",
        json={"question": "What is the leave policy?"},
    )

    assert response.status_code == 200

    data = response.json()

    assert "don't have enough verified evidence" in data["answer"]
    assert data["verification"]["overall_verdict"] == (
        "insufficient_evidence"
    )
