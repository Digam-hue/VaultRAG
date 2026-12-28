import unicodedata


MAX_ANSWER_LENGTH = 12_000


class OutputGuardrailError(RuntimeError):
    """Raised when generated output violates safety constraints."""


class OutputGuardrails:
    """Validate generated answer content before returning it."""

    def __init__(
        self,
        max_answer_length: int = MAX_ANSWER_LENGTH,
    ) -> None:
        if max_answer_length < 1:
            raise ValueError("Maximum answer length must be positive.")

        self.max_answer_length = max_answer_length

    def validate_answer(self, answer: str) -> str:
        if not isinstance(answer, str):
            raise OutputGuardrailError(
                "Generated answer must be a string."
            )

        normalized = answer.strip()

        if not normalized:
            raise OutputGuardrailError(
                "Generated answer is empty."
            )

        if len(normalized) > self.max_answer_length:
            raise OutputGuardrailError(
                "Generated answer exceeds the maximum allowed length."
            )

        for character in normalized:
            if (
                unicodedata.category(character) == "Cc"
                and character not in {"\n", "\t"}
            ):
                raise OutputGuardrailError(
                    "Generated answer contains unsupported control characters."
                )

        return normalized