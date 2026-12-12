
from collections.abc import Sequence

from sentence_transformers import SentenceTransformer

from app.embeddings.base import EmbeddingVector


class LocalSentenceTransformerProvider:
    """Local CPU embedding provider for evaluation experiments."""

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        batch_size: int = 8,
    ) -> None:
        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero")

        self.model = SentenceTransformer(
            model_name,
            device="cpu",
        )
        self.batch_size = batch_size

    def embed_documents(
        self,
        texts: Sequence[str],
    ) -> list[EmbeddingVector]:

        if not texts:
            return []

        if any(not text.strip() for text in texts):
            raise ValueError("Document text cannot be empty")

        vectors = self.model.encode(
            list(texts),
            batch_size=self.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )

        return vectors.tolist()

    def embed_query(self, text: str) -> EmbeddingVector:

        if not text.strip():
            raise ValueError("Query text cannot be empty")

        vector = self.model.encode(
            text,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )

        return vector.tolist()
