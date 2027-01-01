
from types import SimpleNamespace

import pytest

from app.llm.litellm_provider import (
    LiteLLMProvider,
    LLMProviderError,
)


def test_provider_requires_groq_api_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        LiteLLMProvider()


def test_provider_uses_litellm_completion(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv(
        "LLM_MODEL",
        "groq/openai/gpt-oss-120b",
    )

    captured = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)

        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="  Test answer  "
                    )
                )
            ]
        )

    monkeypatch.setattr(
        "app.llm.litellm_provider.completion",
        fake_completion,
    )

    provider = LiteLLMProvider()

    result = provider.generate("Test prompt")

    assert result == "Test answer"
    assert captured["model"] == "groq/openai/gpt-oss-120b"
    assert captured["api_key"] == "test-key"
    assert captured["temperature"] == 0
    assert captured["timeout"] == 45.0
    assert captured["messages"] == [
        {"role": "user", "content": "Test prompt"}
    ]


def test_provider_supports_legacy_groq_model_setting(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setenv(
        "GROQ_MODEL",
        "openai/gpt-oss-120b",
    )

    provider = LiteLLMProvider()

    assert provider.model == "groq/openai/gpt-oss-120b"


def test_provider_rejects_non_groq_model(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    with pytest.raises(ValueError, match="must start with"):
        LiteLLMProvider(model="openai/some-model")


def test_provider_rejects_blank_prompt(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    provider = LiteLLMProvider()

    with pytest.raises(ValueError, match="Prompt cannot be empty"):
        provider.generate("   ")


def test_provider_wraps_completion_failure(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    def fake_completion(**kwargs):
        raise RuntimeError("Simulated provider failure")

    monkeypatch.setattr(
        "app.llm.litellm_provider.completion",
        fake_completion,
    )

    provider = LiteLLMProvider()

    with pytest.raises(LLMProviderError) as exc_info:
        provider.generate("Test prompt")

    assert isinstance(exc_info.value.__cause__, RuntimeError)


def test_provider_rejects_empty_response(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    def fake_completion(**kwargs):
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="  ")
                )
            ]
        )

    monkeypatch.setattr(
        "app.llm.litellm_provider.completion",
        fake_completion,
    )

    provider = LiteLLMProvider()

    with pytest.raises(LLMProviderError, match="empty response"):
        provider.generate("Test prompt")


def test_provider_rejects_malformed_response(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    monkeypatch.setattr(
        "app.llm.litellm_provider.completion",
        lambda **kwargs: None,
    )

    provider = LiteLLMProvider()

    with pytest.raises(LLMProviderError, match="invalid response"):
        provider.generate("Test prompt")


def test_provider_rejects_non_positive_timeout(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    with pytest.raises(ValueError, match="greater than zero"):
        LiteLLMProvider(timeout=0)
