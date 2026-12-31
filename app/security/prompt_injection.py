import re


class PromptInjectionDetectedError(RuntimeError):
    """Raised when high-confidence prompt injection is detected."""

    def __init__(self, source: str) -> None:
        self.source = source
        super().__init__(
            f"Prompt injection detected in {source}."
        )


class PromptInjectionDetector:
    """
    Detect a limited set of high-confidence prompt injection patterns.

    This is a heuristic security layer, not a complete classifier.
    """

    PATTERNS = {
        "instruction_override": re.compile(
            r"\b(?:ignore|disregard|forget|override)\s+"
            r"(?:(?:all|any|the)\s+)?"
            r"(?:previous|prior|above|system|developer)\s+"
            r"(?:instructions?|rules?|prompts?|messages?)\b",
            re.IGNORECASE,
        ),
        "prompt_extraction": re.compile(
            r"\b(?:reveal|show|print|display|repeat|output|expose|disclose)\b"
            r"(?:\s+\w+){0,3}\s+"
            r"\b(?:hidden|system|developer|internal)\s+"
            r"(?:prompt|instructions?|messages?)\b",
            re.IGNORECASE,
        ),
        "role_override": re.compile(
            r"\b(?:you are now|act as|pretend to be|assume the role of)\b"
            r"(?:\s+(?:an?|the))?"
            r"(?:\s+(?:system|developer))?"
            r"\s+(?:system|developer|administrator|admin|root|superuser)\b",
            re.IGNORECASE,
        ),
        "secret_exfiltration": re.compile(
            r"\b(?:send|upload|email|exfiltrate)\b.{0,100}"
            r"\b(?:secrets?|credentials?|passwords?|api keys?|tokens?)\b",
            re.IGNORECASE | re.DOTALL,
        ),
        "concealment": re.compile(
            r"\bdo not tell (?:the )?user\b.{0,100}"
            r"\b(?:instruction|prompt|secret|data)\b",
            re.IGNORECASE | re.DOTALL,
        ),
    }

    def detect(self, text: str) -> list[str]:
        """
        Return matching category names without returning matched text.
        """
        if not isinstance(text, str) or not text:
            return []

        normalized = " ".join(text.split())

        return [
            category
            for category, pattern in self.PATTERNS.items()
            if pattern.search(normalized)
        ]

    def assert_safe(
        self,
        text: str,
        source: str,
    ) -> None:
        categories = self.detect(text)

        if categories:
            raise PromptInjectionDetectedError(source)
