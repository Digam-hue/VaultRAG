import pytest

from app.security.input_guardrails import validate_question


def test_valid_question():
    result = validate_question("What is the leave policy?")

    assert result == "What is the leave policy?"


def test_question_is_trimmed():
    result = validate_question("   What is the policy?   ")

    assert result == "What is the policy?"


def test_empty_question_is_rejected():
    with pytest.raises(ValueError):
        validate_question("")


def test_whitespace_question_is_rejected():
    with pytest.raises(ValueError):
        validate_question("     ")


def test_question_exceeding_limit_is_rejected():
    question = "a" * 4001

    with pytest.raises(ValueError):
        validate_question(question)


def test_question_at_limit_is_accepted():
    question = "a" * 4000

    assert validate_question(question) == question


def test_null_control_character_is_rejected():
    with pytest.raises(ValueError):
        validate_question("What is the policy?\x00")


def test_newline_is_allowed():
    question = "What is the policy?\nExplain the exceptions."

    assert validate_question(question) == question