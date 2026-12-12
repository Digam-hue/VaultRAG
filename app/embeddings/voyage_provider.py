
import os
import time
from collections.abc import Sequence
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.embeddings.base import EmbeddingVector


class VoyageEmbeddingProvider:
    """Generate retrieval embeddings using Voyage AI with retry support."""

    API_URL = "https://api.voyageai.com/v1/embeddings"

    RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        max_retries: int = 4,
        initial_backoff: float = 2.0,
        max_backoff: float = 10.0,
    ) -> None:
        token = api_key or os.getenv("VOYAGE_API_KEY")

        if not token:
            raise ValueError(
                "VOYAGE_API_KEY is missing. Add it to your .env file."
            )

        if max_retries < 0:
            raise ValueError("max_retries cannot be negative")

        self.model = model or os.getenv(
            "VOYAGE_EMBEDDING_MODEL",
            "voyage-4-lite",
        )
        self.api_key = token
        self.max_retries = max_retries
        self.initial_backoff = initial_backoff
        self.max_backoff = max_backoff

    def _get_retry_after(self, response: httpx.Response) -> float | None:
        """Read Retry-After as seconds or an HTTP date."""

        value = response.headers.get("Retry-After")

        if not value:
            return None

        try:
            return max(0.0, float(value))
        except ValueError:
            pass

        try:
            retry_time = parsedate_to_datetime(value)

            if retry_time.tzinfo is None:
                retry_time = retry_time.replace(tzinfo=timezone.utc)

            return max(
                0.0,
                (retry_time - datetime.now(timezone.utc)).total_seconds(),
            )
        except (TypeError, ValueError, OverflowError):
            return None

    def _post_with_retry(
        self,
        texts: list[str],
        input_type: str,
    ) -> httpx.Response:
        payload = {
            "input": texts,
            "model": self.model,
            "input_type": input_type,
            "output_dtype": "float",
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        for attempt in range(self.max_retries + 1):
            try:
                response = httpx.post(
                    self.API_URL,
                    headers=headers,
                    json=payload,
                    timeout=60.0,
                )

                if response.status_code not in self.RETRYABLE_STATUS_CODES:
                    response.raise_for_status()
                    return response

                if attempt == self.max_retries:
                    response.raise_for_status()

                retry_after = self._get_retry_after(response)

                backoff = min(
                    self.initial_backoff * (2 ** attempt),
                    self.max_backoff,
                )

                wait_time = (
                    retry_after
                    if retry_after is not None
                    else backoff
                )

                print(
                    f"Voyage API returned HTTP {response.status_code}. "
                    f"Retrying in {wait_time:.1f} seconds "
                    f"(attempt {attempt + 1}/{self.max_retries})."
                )

                time.sleep(wait_time)

            except (
                httpx.TimeoutException,
                httpx.NetworkError,
            ):
                if attempt == self.max_retries:
                    raise

                wait_time = min(
                    self.initial_backoff * (2 ** attempt),
                    self.max_backoff,
                )

                print(
                    "Voyage API network/timeout error. "
                    f"Retrying in {wait_time:.1f} seconds."
                )

                time.sleep(wait_time)

        raise RuntimeError("Voyage embedding retries exhausted.")

    def _embed(
        self,
        texts: list[str],
        input_type: str,
    ) -> list[EmbeddingVector]:

        if not texts:
            return []

        response = self._post_with_retry(texts, input_type)
        payload: Any = response.json()

        data = payload.get("data") if isinstance(payload, dict) else None

        if not isinstance(data, list) or len(data) != len(texts):
            raise RuntimeError(
                "Voyage returned an invalid number of embeddings."
            )

        data = sorted(data, key=lambda item: item.get("index", -1))

        vectors: list[EmbeddingVector] = []

        for item in data:
            embedding = item.get("embedding")

            if (
                not isinstance(embedding, list)
                or not embedding
                or not all(
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    for value in embedding
                )
            ):
                raise RuntimeError(
                    "Voyage returned an invalid embedding vector."
                )

            vectors.append([float(value) for value in embedding])

        dimensions = len(vectors[0])

        if any(len(vector) != dimensions for vector in vectors):
            raise RuntimeError(
                "Voyage returned embeddings with inconsistent dimensions."
            )

        return vectors

    def embed_documents(
        self,
        texts: Sequence[str],
    ) -> list[EmbeddingVector]:
        return self._embed(list(texts), input_type="document")

    def embed_query(self, text: str) -> EmbeddingVector:
        if not text.strip():
            raise ValueError("Query text cannot be empty")

        vectors = self._embed([text], input_type="query")
        return vectors[0]
