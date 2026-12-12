import math
import os
from collections.abc import Sequence

import httpx


class VoyageReranker:
    """Rerank candidate documents using Voyage AI."""

    API_URL = "https://api.voyageai.com/v1/rerank"

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
    ) -> None:
        token = api_key or os.getenv("VOYAGE_API_KEY")

        if not token:
            raise ValueError("VOYAGE_API_KEY is missing.")

        self.api_key = token
        self.model = model or os.getenv(
            "VOYAGE_RERANK_MODEL",
            "rerank-3-lite",
        )

    def rerank(
        self,
        query: str,
        documents: Sequence[str],
        top_k: int | None = None,
    ) -> list[dict]:

        if not query.strip():
            raise ValueError("Query cannot be empty")

        if not documents:
            return []

        if any(not document.strip() for document in documents):
            raise ValueError("Documents cannot contain empty text")

        if top_k is not None and top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        payload = {
            "query": query,
            "documents": list(documents),
            "model": self.model,
            "top_k": top_k,
            "return_documents": False,
            "truncation": True,
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            response = httpx.post(
                self.API_URL,
                headers=headers,
                json=payload,
                timeout=60.0,
            )
            response.raise_for_status()

        except httpx.HTTPError as exc:
            raise RuntimeError(
                "Voyage reranking request failed."
            ) from exc

        result = response.json()
        data = result.get("data") if isinstance(result, dict) else None

        if not isinstance(data, list):
            raise RuntimeError("Voyage returned an invalid reranking response.")

        ranked_results = []
        seen_indices = set()

        for item in data:
            if not isinstance(item, dict):
                raise RuntimeError("Invalid reranking result item.")

            index = item.get("index")
            score = item.get("relevance_score")

            if (
                not isinstance(index, int)
                or isinstance(index, bool)
                or index < 0
                or index >= len(documents)
            ):
                raise RuntimeError("Voyage returned an invalid document index.")

            if index in seen_indices:
                raise RuntimeError("Voyage returned a duplicate document index.")

            if (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not math.isfinite(score)
            ):
                raise RuntimeError("Voyage returned an invalid relevance score.")

            seen_indices.add(index)

            ranked_results.append({
                "index": index,
                "relevance_score": float(score),
            })

        return ranked_results