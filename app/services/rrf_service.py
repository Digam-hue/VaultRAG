#rrf = reciprocal rank fusion
from collections.abc import Sequence


class RRFService:
    """Combine ranked retrieval lists using Reciprocal Rank Fusion."""

    def __init__(self, k: int = 60) -> None:
        if k <= 0:
            raise ValueError("RRF k must be greater than zero")

        self.k = k

    @staticmethod
    def _chunk_key(document: dict) -> tuple:
        """Identify the same chunk across retrieval methods."""

        metadata = document.get("metadata") or {}

        document_id = metadata.get("document_id")
        chunk_id = metadata.get("chunk_id")

        if document_id is not None and chunk_id is not None:
            return ("chunk", document_id, chunk_id)

        return (
            "content",
            metadata.get("source"),
            document.get("page_content", ""),
        )

    def fuse(
        self,
        result_lists: dict[str, Sequence[dict]],
        top_k: int | None = None,
    ) -> list[dict]:
        """
        Fuse multiple ranked result lists.

        result_lists example:
        {
            "vector": [...],
            "bm25": [...],
        }

        Ranks are 1-based.
        """

        if top_k is not None and top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        fused_documents = {}
        scores = {}

        for method, results in result_lists.items():
            seen_in_method = set()

            for rank, document in enumerate(results, start=1):
                key = self._chunk_key(document)

                # A duplicate inside one branch must not contribute twice.
                if key in seen_in_method:
                    continue

                seen_in_method.add(key)

                if key not in fused_documents:
                    item = dict(document)
                    item["metadata"] = dict(
                        document.get("metadata") or {}
                    )
                    item["retrieval_methods"] = []
                    item["retrieval_ranks"] = {}
                    item["retrieval_scores"] = {}
                    item["rrf_score"] = 0.0

                    fused_documents[key] = item
                    scores[key] = 0.0

                item = fused_documents[key]

                item["retrieval_methods"].append(method)
                item["retrieval_ranks"][method] = rank

                if method == "vector" and "distance" in document:
                    item["retrieval_scores"]["vector_distance"] = (
                        document["distance"]
                    )

                if method == "bm25" and "score" in document:
                    item["retrieval_scores"]["bm25_score"] = (
                        document["score"]
                    )

                contribution = 1.0 / (self.k + rank)
                scores[key] += contribution

        ranked_documents = []

        for key, document in fused_documents.items():
            document["rrf_score"] = scores[key]
            ranked_documents.append(document)

        ranked_documents.sort(
            key=lambda item: item["rrf_score"],
            reverse=True,
        )

        if top_k is not None:
            return ranked_documents[:top_k]

        return ranked_documents
