
from collections.abc import Sequence

import numpy as np


class LocalCrossEncoderReranker:
    """
    Evaluation-only reranker using a local Sentence Transformers
    cross-encoder model.

    It scores each (query, document) pair and ranks by relevance.
    No external API calls are made.
    """

    def __init__(
        self,
        model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
        batch_size: int = 8,
        model=None,
    ) -> None:
        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero")

        if model is None:
            from sentence_transformers import CrossEncoder

            model = CrossEncoder(
                model_name,
                device="cpu",
                max_length=512,
            )

        self.model = model
        self.model_name = model_name
        self.batch_size = batch_size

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

        pairs = [
            [query, document]
            for document in documents
        ]

        scores = self.model.predict(
            pairs,
            batch_size=self.batch_size,
            show_progress_bar=False,
        )

        scores = np.asarray(scores, dtype=np.float32).reshape(-1)

        if len(scores) != len(documents):
            raise RuntimeError(
                "Cross-encoder returned an incorrect number of scores"
            )

        if not np.isfinite(scores).all():
            raise RuntimeError(
                "Cross-encoder returned non-finite scores"
            )

        ranked_indices = np.argsort(-scores, kind="stable")

        if top_k is not None:
            ranked_indices = ranked_indices[:top_k]

        return [
            {
                "index": int(index),
                "relevance_score": float(scores[index]),
            }
            for index in ranked_indices
        ]
