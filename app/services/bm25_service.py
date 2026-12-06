
import re
from rank_bm25 import BM25Okapi


class BM25Service:
    """Rank document chunks using BM25 keyword relevance."""

    @staticmethod
    def tokenize(text: str) -> list[str]:
        """Convert text into lowercase word tokens."""
        return re.findall(r"\b\w+\b", text.lower())

    def search(
        self,
        question: str,
        documents: list[dict],
        top_k: int = 5,
    ) -> list[dict]:
        if not question.strip():
            raise ValueError("Question cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        query_tokens = self.tokenize(question)

        if not query_tokens or not documents:
            return []

        # Tokenize each chunk and retain its original index.
        tokenized_documents = []
        valid_documents = []

        for document in documents:
            tokens = self.tokenize(document["page_content"])

            if tokens:
                tokenized_documents.append(tokens)
                valid_documents.append(document)

        if not tokenized_documents:
            return []

        # Build BM25 index over the authorized corpus.
        bm25 = BM25Okapi(tokenized_documents)

        scores = bm25.get_scores(query_tokens)
        query_terms = set(query_tokens)

        ranked_results = []

        for index, score in enumerate(scores):
            document_tokens = set(tokenized_documents[index])

            # Don't return chunks with no query-term overlap.
            if not query_terms.intersection(document_tokens):
                continue

            ranked_results.append(
                {
                    "page_content": valid_documents[index]["page_content"],
                    "metadata": valid_documents[index]["metadata"],
                    "score": float(score),
                }
            )

        ranked_results.sort(
            key=lambda item: item["score"],
            reverse=True,
        )

        return ranked_results[:top_k]
