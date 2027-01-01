
import os

from litellm import completion


class LLMProviderError(RuntimeError):
    """Raised when the configured LLM provider fails."""


class LiteLLMProvider:
    """Provider-independent LLM interface implemented through LiteLLM."""

    DEFAULT_MODEL = "groq/openai/gpt-oss-120b"
    DEFAULT_TIMEOUT = 45.0

    def __init__(
        self,
        model: str | None = None,
        timeout: float | None = None,
    ) -> None:
        api_key = os.getenv("GROQ_API_KEY")

        if not api_key:
            raise ValueError("GROQ_API_KEY is not configured")

        # Support the existing GROQ_MODEL setting during migration.
        configured_model = model or os.getenv("LLM_MODEL")

        if not configured_model:
            legacy_model = os.getenv(
                "GROQ_MODEL",
                "openai/gpt-oss-120b",
            )
            configured_model = (
                legacy_model
                if legacy_model.startswith("groq/")
                else f"groq/{legacy_model}"
            )

        if not configured_model.startswith("groq/"):
            raise ValueError(
                "This batch supports Groq models through LiteLLM. "
                "The model must start with 'groq/'."
            )

        configured_timeout = (
            timeout
            if timeout is not None
            else float(
                os.getenv(
                    "LLM_TIMEOUT_SECONDS",
                    str(self.DEFAULT_TIMEOUT),
                )
            )
        )

        if configured_timeout <= 0:
            raise ValueError("LLM timeout must be greater than zero")

        self.api_key = api_key
        self.model = configured_model
        self.timeout = configured_timeout

    def generate(self, prompt: str) -> str:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt cannot be empty")

        try:
            response = completion(
                model=self.model,
                api_key=self.api_key,
                messages=[
                    {
                        "role": "user",
                        "content": prompt,
                    }
                ],
                temperature=0,
                timeout=self.timeout,
            )

        except Exception as exc:
            # Do not expose provider internals or credentials
            # through application-level error messages.
            raise LLMProviderError(
                "The configured LLM provider request failed."
            ) from exc

        try:
            content = response.choices[0].message.content
        except (AttributeError, IndexError, TypeError) as exc:
            raise LLMProviderError(
                "The LLM provider returned an invalid response."
            ) from exc

        if not isinstance(content, str) or not content.strip():
            raise LLMProviderError(
                "The LLM provider returned an empty response."
            )

        return content.strip()
