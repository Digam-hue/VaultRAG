
import json

import pytest

from app.services.evidence_verification_service import (
    ABSTENTION_ANSWER,
    EvidenceVerificationError,
    EvidenceVerificationService,
)


class FakeLLMProvider:
    def __init__(self, response):
        self.response = response
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)

        if isinstance(self.response, Exception):
            raise self.response

        if isinstance(self.response, str):
            return self.response

        return json.dumps(self.response)


DOCUMENTS = [
    {
        "page_content": (
            "Employees can carry forward a maximum of "
            "12 annual leave days."
        ),
        "metadata": {
            "source": "HR/leave_policy.txt",
            "document_id": "hr-001",
            "chunk_id": 0,
        },
    },
    {
        "page_content": (
            "Employees must submit leave requests "
            "through the HR portal."
        ),
        "metadata": {
            "source": "HR/leave_procedure.txt",
            "document_id": "hr-002",
            "chunk_id": 1,
        },
    },
]


SUPPORTED_RESPONSE = {
    "question_relevance": "relevant",
    "overall_verdict": "supported",
    "claims": [
        {
            "claim": (
                "Employees can carry forward "
                "12 annual leave days."
            ),
            "verdict": "supported",
            "evidence_ids": [1],
        }
    ],
}


def test_verifies_supported_answer():
    provider = FakeLLMProvider(SUPPORTED_RESPONSE)
    service = EvidenceVerificationService(provider)

    result = service.verify(
        question="How many leave days can employees carry forward?",
        answer="Employees can carry forward 12 days [1].",
        documents=DOCUMENTS,
    )

    assert result["question_relevance"] == "relevant"
    assert result["overall_verdict"] == "supported"
    assert result["claims"][0]["verdict"] == "supported"
    assert result["claims"][0]["evidence_ids"] == [1]
    assert len(provider.prompts) == 1


def test_verification_prompt_contains_question_answer_and_evidence():
    provider = FakeLLMProvider(SUPPORTED_RESPONSE)
    service = EvidenceVerificationService(provider)

    service.verify(
        question="How many leave days?",
        answer="12 days [1].",
        documents=DOCUMENTS,
    )

    prompt = provider.prompts[0]

    assert "How many leave days?" in prompt
    assert "12 days [1]." in prompt
    assert "HR/leave_policy.txt" in prompt
    assert "evidence_id" in prompt
    assert "Do not use outside knowledge." in prompt


@pytest.mark.parametrize(
    "response",
    [
        {
            "question_relevance": "irrelevant",
            "overall_verdict": "supported",
            "claims": [
                {
                    "claim": "Employees receive 12 days.",
                    "verdict": "supported",
                    "evidence_ids": [1],
                }
            ],
        },
        {
            "question_relevance": "relevant",
            "overall_verdict": "unsupported",
            "claims": [
                {
                    "claim": "Employees receive 50 days.",
                    "verdict": "unsupported",
                    "evidence_ids": [],
                }
            ],
        },
        {
            "question_relevance": "relevant",
            "overall_verdict": "insufficient_evidence",
            "claims": [],
        },
    ],
)
def test_accepts_valid_negative_verdicts(response):
    provider = FakeLLMProvider(response)
    service = EvidenceVerificationService(provider)

    result = service.verify(
        question="How many leave days?",
        answer="Employees receive 50 days.",
        documents=DOCUMENTS,
    )

    assert result["overall_verdict"] in {
        "unsupported",
        "insufficient_evidence",
    } or result["question_relevance"] == "irrelevant"


def test_preserves_conflicting_evidence_verdict():
    response = {
        "question_relevance": "relevant",
        "overall_verdict": "conflicting_evidence",
        "claims": [
            {
                "claim": "One policy says 5 days.",
                "verdict": "supported",
                "evidence_ids": [1],
            },
            {
                "claim": "Another policy says 12 days.",
                "verdict": "supported",
                "evidence_ids": [2],
            },
        ],
    }

    provider = FakeLLMProvider(response)
    service = EvidenceVerificationService(provider)

    result = service.verify(
        question="What is the carry-forward limit?",
        answer=(
            "One document says 5 days [1], "
            "while another says 12 days [2]."
        ),
        documents=DOCUMENTS,
    )

    assert result["overall_verdict"] == "conflicting_evidence"
    assert len(result["claims"]) == 2
    assert result["claims"][0]["evidence_ids"] == [1]
    assert result["claims"][1]["evidence_ids"] == [2]


@pytest.mark.parametrize(
    "evidence_ids",
    [
        [0],
        [3],
        [-1],
        ["1"],
        [1.0],
        [True],
    ],
)
def test_rejects_invalid_evidence_ids(evidence_ids):
    response = {
        "question_relevance": "relevant",
        "overall_verdict": "supported",
        "claims": [
            {
                "claim": "Employees receive 12 days.",
                "verdict": "supported",
                "evidence_ids": evidence_ids,
            }
        ],
    }

    service = EvidenceVerificationService(
        FakeLLMProvider(response)
    )

    with pytest.raises(EvidenceVerificationError):
        service.verify(
            question="How many leave days?",
            answer="12 days [1].",
            documents=DOCUMENTS,
        )


def test_rejects_supported_claim_without_evidence():
    response = {
        "question_relevance": "relevant",
        "overall_verdict": "supported",
        "claims": [
            {
                "claim": "Employees receive 12 days.",
                "verdict": "supported",
                "evidence_ids": [],
            }
        ],
    }

    service = EvidenceVerificationService(
        FakeLLMProvider(response)
    )

    with pytest.raises(EvidenceVerificationError):
        service.verify(
            question="How many leave days?",
            answer="12 days.",
            documents=DOCUMENTS,
        )


def test_rejects_overall_supported_with_unsupported_claim():
    response = {
        "question_relevance": "relevant",
        "overall_verdict": "supported",
        "claims": [
            {
                "claim": "Employees receive 50 days.",
                "verdict": "unsupported",
                "evidence_ids": [],
            }
        ],
    }

    service = EvidenceVerificationService(
        FakeLLMProvider(response)
    )

    with pytest.raises(EvidenceVerificationError):
        service.verify(
            question="How many leave days?",
            answer="50 days.",
            documents=DOCUMENTS,
        )


@pytest.mark.parametrize(
    "response",
    [
        "not json",
        "",
        "null",
        "[]",
        '{"question_relevance": "relevant"}',
    ],
)
def test_rejects_malformed_or_incomplete_response(response):
    service = EvidenceVerificationService(
        FakeLLMProvider(response)
    )

    with pytest.raises(EvidenceVerificationError):
        service.verify(
            question="How many leave days?",
            answer="12 days.",
            documents=DOCUMENTS,
        )


def test_rejects_invalid_question_relevance():
    response = {
        "question_relevance": "maybe",
        "overall_verdict": "supported",
        "claims": [],
    }

    service = EvidenceVerificationService(
        FakeLLMProvider(response)
    )

    with pytest.raises(EvidenceVerificationError):
        service.verify(
            question="Question?",
            answer="Answer.",
            documents=DOCUMENTS,
        )


def test_rejects_invalid_overall_verdict():
    response = {
        "question_relevance": "relevant",
        "overall_verdict": "probably_correct",
        "claims": [],
    }

    service = EvidenceVerificationService(
        FakeLLMProvider(response)
    )

    with pytest.raises(EvidenceVerificationError):
        service.verify(
            question="Question?",
            answer="Answer.",
            documents=DOCUMENTS,
        )


def test_rejects_invalid_claim_verdict():
    response = {
        "question_relevance": "relevant",
        "overall_verdict": "supported",
        "claims": [
            {
                "claim": "Employees receive 12 days.",
                "verdict": "maybe",
                "evidence_ids": [1],
            }
        ],
    }

    service = EvidenceVerificationService(
        FakeLLMProvider(response)
    )

    with pytest.raises(EvidenceVerificationError):
        service.verify(
            question="Question?",
            answer="Answer.",
            documents=DOCUMENTS,
        )


def test_empty_documents_return_insufficient_evidence():
    provider = FakeLLMProvider(SUPPORTED_RESPONSE)
    service = EvidenceVerificationService(provider)

    result = service.verify(
        question="What is the policy?",
        answer="Some answer.",
        documents=[],
    )

    assert result["overall_verdict"] == "insufficient_evidence"
    assert result["claims"] == []
    assert provider.prompts == []


def test_rejects_blank_question():
    service = EvidenceVerificationService(
        FakeLLMProvider(SUPPORTED_RESPONSE)
    )

    with pytest.raises(ValueError, match="Question cannot be empty"):
        service.verify(
            question="   ",
            answer="Some answer.",
            documents=DOCUMENTS,
        )


def test_rejects_blank_answer():
    service = EvidenceVerificationService(
        FakeLLMProvider(SUPPORTED_RESPONSE)
    )

    with pytest.raises(ValueError, match="Answer cannot be empty"):
        service.verify(
            question="What is the policy?",
            answer="   ",
            documents=DOCUMENTS,
        )


def test_provider_failure_propagates():
    service = EvidenceVerificationService(
        FakeLLMProvider(RuntimeError("Provider unavailable"))
    )

    with pytest.raises(RuntimeError, match="Provider unavailable"):
        service.verify(
            question="What is the policy?",
            answer="Some answer.",
            documents=DOCUMENTS,
        )
