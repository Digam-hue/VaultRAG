import unicodedata


MAX_QUESTION_LENGTH = 4000


def validate_question(question: str) -> str:
    """
    Normalize and validate a user-supplied RAG question.
    """

    normalized = question.strip()

    if not normalized:
        raise ValueError("Question cannot be empty.")

    if len(normalized) > MAX_QUESTION_LENGTH:
        raise ValueError(
            f"Question cannot exceed {MAX_QUESTION_LENGTH} characters."
        )

    for character in normalized:
        if (
            unicodedata.category(character) == "Cc"
            and character not in {"\n", "\t"}
        ):
            raise ValueError(
                "Question contains unsupported control characters."
            )

    return normalized