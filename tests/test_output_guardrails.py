import pytest

from app.security.output_guardrails import (
    OutputGuardrailError,
    OutputGuardrails,
)


@pytest.fixture
def guardrails():
    return OutputGuardrails()


def test_valid_answer_is_accepted(guardrails):
    answer = "Employees receive 30 days of annual leave."

    assert guardrails.validate_answer(answer) == answer


def test_answer_is_trimmed(guardrails):
    answer = "   Employees receive 30 days.   "

    assert guardrails.validate_answer(answer) == (
        "Employees receive 30 days."
    )


@pytest.mark.parametrize(
    "answer",
    [
        "",
        "   ",
        "\n\t  ",
    ],
)
def test_empty_answers_are_rejected(guardrails, answer):
    with pytest.raises(OutputGuardrailError):
        guardrails.validate_answer(answer)


def test_answer_exceeding_limit_is_rejected(guardrails):
    answer = "a" * 12001

    with pytest.raises(OutputGuardrailError):
        guardrails.validate_answer(answer)


def test_answer_at_limit_is_accepted(guardrails):
    answer = "a" * 12000

    assert guardrails.validate_answer(answer) == answer


def test_null_control_character_is_rejected(guardrails):
    answer = "The leave policy is 30 days.\x00"

    with pytest.raises(OutputGuardrailError):
        guardrails.validate_answer(answer)


def test_newline_and_tab_are_allowed(guardrails):
    answer = "Leave policy:\n\t30 days"

    assert guardrails.validate_answer(answer) == answer


@pytest.mark.parametrize(
    "answer",
    [
        None,
        123,
        ["An answer"],
        {"answer": "Some text"},
    ],
)
def test_non_string_output_is_rejected(guardrails, answer):
    with pytest.raises(OutputGuardrailError):
        guardrails.validate_answer(answer)


def test_custom_maximum_answer_length():
    guardrails = OutputGuardrails(max_answer_length=100)

    answer = "a" * 101

    with pytest.raises(OutputGuardrailError):
        guardrails.validate_answer(answer)


def test_invalid_maximum_answer_length_is_rejected():
    with pytest.raises(ValueError):
        OutputGuardrails(max_answer_length=0)