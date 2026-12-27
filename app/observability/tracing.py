
import logging
import os
from contextlib import contextmanager
from collections.abc import Iterator
from typing import Any

logger = logging.getLogger(__name__)


from dotenv import load_dotenv

load_dotenv(".env")

def is_langsmith_tracing_enabled() -> bool:
    """Return True only when tracing and its API key are configured."""

    tracing_enabled = (
        os.getenv("LANGSMITH_TRACING", "false").lower()
        in {"true", "1", "yes"}
    )

    api_key_available = bool(
        os.getenv("LANGSMITH_API_KEY", "").strip()
    )

    return tracing_enabled and api_key_available


@contextmanager
def trace_span(
    name: str,
    inputs: dict,
    metadata: dict | None = None,
    run_type: str = "chain",
) -> Iterator[Any | None]:
    """
    Create a LangSmith span when tracing is configured.

    The caller is responsible for supplying sanitized inputs.
    When tracing is disabled, this becomes a no-op context manager.
    """

    if not is_langsmith_tracing_enabled():
        yield None
        return

    try:
        from langsmith import trace

    except ImportError:
        logger.warning(
            "LangSmith SDK is not installed. Tracing is disabled."
        )
        yield None
        return

    with trace(
        name=name,
        run_type=run_type,
        inputs=inputs,
        metadata=metadata or {},
    ) as run:
        yield run
