
# from collections.abc import Sequence

# import numpy as np


# class LocalCrossEncoderReranker:
#     """
#     Evaluation-only reranker using a local Sentence Transformers
#     cross-encoder model.

#     It scores each (query, document) pair and ranks by relevance.
#     No external API calls are made.
#     """

#     def __init__(
#         self,
#         model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
#         batch_size: int = 8,
#         model=None,
#     ) -> None:
#         if batch_size <= 0:
#             raise ValueError("batch_size must be greater than zero")

#         if model is None:
#             from sentence_transformers import CrossEncoder

#             model = CrossEncoder(
#                 model_name,
#                 device="cpu",
#                 max_length=512,
#             )

#         self.model = model
#         self.model_name = model_name
#         self.batch_size = batch_size

#     def rerank(
#         self,
#         query: str,
#         documents: Sequence[str],
#         top_k: int | None = None,
#     ) -> list[dict]:

#         if not query.strip():
#             raise ValueError("Query cannot be empty")

#         if not documents:
#             return []

#         if any(not document.strip() for document in documents):
#             raise ValueError("Documents cannot contain empty text")

#         if top_k is not None and top_k <= 0:
#             raise ValueError("top_k must be greater than zero")

#         pairs = [
#             [query, document]
#             for document in documents
#         ]

#         scores = self.model.predict(
#             pairs,
#             batch_size=self.batch_size,
#             show_progress_bar=False,
#         )

#         scores = np.asarray(scores, dtype=np.float32).reshape(-1)

#         if len(scores) != len(documents):
#             raise RuntimeError(
#                 "Cross-encoder returned an incorrect number of scores"
#             )

#         if not np.isfinite(scores).all():
#             raise RuntimeError(
#                 "Cross-encoder returned non-finite scores"
#             )

#         ranked_indices = np.argsort(-scores, kind="stable")

#         if top_k is not None:
#             ranked_indices = ranked_indices[:top_k]

#         return [
#             {
#                 "index": int(index),
#                 "relevance_score": float(scores[index]),
#             }
#             for index in ranked_indices
#         ]



from collections.abc import Sequence

import numpy as np


class LocalCrossEncoderReranker:
    """TinyBERT using Sentence Transformers / PyTorch."""

    def __init__(
        self,
        model_name: str = "cross-encoder/ms-marco-TinyBERT-L-2-v2",
        batch_size: int = 8,
        max_length: int = 256,
        model=None,
    ) -> None:
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")

        if model is None:
            from sentence_transformers import CrossEncoder

            model = CrossEncoder(
                model_name,
                device="cpu",
                max_length=max_length,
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

        if top_k is not None and top_k <= 0:
            raise ValueError("top_k must be positive")

        if any(not doc.strip() for doc in documents):
            raise ValueError("Documents cannot be empty")

        pairs = [[query, doc] for doc in documents]

        scores = self.model.predict(
            pairs,
            batch_size=self.batch_size,
            show_progress_bar=False,
        )

        scores = np.asarray(scores, dtype=np.float32).reshape(-1)

        if len(scores) != len(documents):
            raise RuntimeError("Incorrect number of reranker scores")

        if not np.isfinite(scores).all():
            raise RuntimeError("Non-finite reranker scores")

        indices = np.argsort(-scores, kind="stable")

        if top_k is not None:
            indices = indices[:top_k]

        return [
            {
                "index": int(index),
                "relevance_score": float(scores[index]),
            }
            for index in indices
        ]


class FlashRankTinyBertReranker:
    """TinyBERT using FlashRank / ONNX Runtime."""

    def __init__(
        self,
        model_name: str = "ms-marco-TinyBERT-L-2-v2",
        max_length: int = 256,
        ranker=None,
    ) -> None:

        if max_length <= 0:
            raise ValueError("max_length must be positive")

        if ranker is None:
            from flashrank import Ranker

            ranker = Ranker(
                model_name=model_name,
                max_length=max_length,
            )

        self.ranker = ranker
        self.model_name = model_name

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

        if top_k is not None and top_k <= 0:
            raise ValueError("top_k must be positive")

        if any(not doc.strip() for doc in documents):
            raise ValueError("Documents cannot be empty")

        from flashrank import RerankRequest

        passages = [
            {
                "id": str(index),
                "text": document,
            }
            for index, document in enumerate(documents)
        ]

        request = RerankRequest(
            query=query,
            passages=passages,
        )

        ranked_results = self.ranker.rerank(request)

        results = []

        for item in ranked_results:
            index = int(item["id"])
            score = float(item["score"])

            if not 0 <= index < len(documents):
                raise RuntimeError("FlashRank returned invalid document ID")

            if not np.isfinite(score):
                raise RuntimeError("FlashRank returned non-finite score")

            results.append({
                "index": index,
                "relevance_score": score,
            })

        if top_k is not None:
            results = results[:top_k]

        return results


def create_local_reranker(
    provider: str,
    batch_size: int = 8,
):
    """Factory for selecting an evaluation-only reranker."""

    if provider == "flashrank":
        return FlashRankTinyBertReranker()

    if provider == "tinybert":
        return LocalCrossEncoderReranker(
            model_name="cross-encoder/ms-marco-TinyBERT-L-2-v2",
            batch_size=batch_size,
        )

    if provider == "minilm-l6":
        return LocalCrossEncoderReranker(
            model_name="cross-encoder/ms-marco-MiniLM-L-6-v2",
            batch_size=batch_size,
        )

    raise ValueError(f"Unsupported reranker: {provider}")
