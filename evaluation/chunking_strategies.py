
from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any, Protocol

import numpy as np

from app.ingestion.chunker import chunk_text
from app.ingestion.models import ExtractedSection


class EmbeddingProvider(Protocol):
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        ...



def fixed_size_chunks(
    text: str,
    chunk_size: int = 500,
    overlap: int = 90,
) -> list[str]:
    """Baseline fixed-character windows."""
    _validate_sizes(chunk_size, overlap)

    if not text:
        return []

    chunks = []
    step = chunk_size - overlap
    start = 0

    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])

        if end >= len(text):
            break

        start += step

    return chunks


def recursive_chunks(
    text: str,
    chunk_size: int = 500,
    overlap: int = 90,
) -> list[str]:
    """Use the project's existing recursive separator-based chunker."""
    return chunk_text(
        text=text,
        chunk_size=chunk_size,
        overlap=overlap,
    )


def semantic_chunks(
    text: str,
    embedding_provider: EmbeddingProvider,
    max_chunk_size: int = 500,
    similarity_threshold: float = 0.55,
) -> list[str]:
    """
    Group adjacent sentences using local embedding similarity.

    A new chunk begins when adjacent sentences are semantically
    dissimilar or the current chunk reaches max_chunk_size.
    """
    if max_chunk_size <= 0:
        raise ValueError("max_chunk_size must be greater than zero")

    if not -1.0 <= similarity_threshold <= 1.0:
        raise ValueError("similarity_threshold must be between -1 and 1")

    if not text.strip():
        return []

    sentences = re.split(r"(?<=[.!?])(?<!\d\.)\s+", text.strip())
    sentences = [sentence.strip() for sentence in sentences if sentence.strip()]

    if not sentences:
        return []

    if len(sentences) == 1:
        sentence = sentences[0]
        if len(sentence) <= max_chunk_size:
            return [sentence]

        return recursive_chunks(
            sentence,
            chunk_size=max_chunk_size,
            overlap=0,
        )

    vectors = np.asarray(
        embedding_provider.embed_documents(sentences),
        dtype=np.float32,
    )

    if vectors.ndim != 2 or vectors.shape[0] != len(sentences):
        raise ValueError("Embedding provider returned invalid sentence vectors")

    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    vectors = vectors / np.maximum(norms, 1e-12)

    chunks: list[str] = []
    current: list[str] = []
    current_length = 0

    for index, sentence in enumerate(sentences):
        if not current:
            current = [sentence]
            current_length = len(sentence)
            continue

        similarity = float(np.dot(vectors[index - 1], vectors[index]))
        proposed_length = current_length + 1 + len(sentence)

        should_split = (
            similarity < similarity_threshold
            or proposed_length > max_chunk_size
        )

        if should_split:
            chunks.append(" ".join(current))
            current = [sentence]
            current_length = len(sentence)
        else:
            current.append(sentence)
            current_length = proposed_length

        # A single oversized sentence must still be bounded.
        if current_length > max_chunk_size:
            oversized = current.pop()
            if current:
                chunks.append(" ".join(current))
            chunks.extend(
                recursive_chunks(
                    oversized,
                    chunk_size=max_chunk_size,
                    overlap=0,
                )
            )
            current = []
            current_length = 0

    if current:
        chunks.append(" ".join(current))

    return [chunk for chunk in chunks if chunk.strip()]


def parent_child_chunks(
    text: str,
    parent_size: int = 1000,
    child_size: int = 300,
    child_overlap: int = 50,
) -> list[dict[str, Any]]:
    """
    Create small retrieval children linked to larger parent contexts.

    Retrieval is performed on child text. The parent text is retained
    as context for later answer generation.
    """
    _validate_sizes(parent_size, 0)
    _validate_sizes(child_size, child_overlap)

    if child_size > parent_size:
        raise ValueError("child_size cannot exceed parent_size")

    parent_texts = recursive_chunks(
        text=text,
        chunk_size=parent_size,
        overlap=0,
    )

    output: list[dict[str, Any]] = []

    for parent_index, parent_text in enumerate(parent_texts):
        children = recursive_chunks(
            text=parent_text,
            chunk_size=child_size,
            overlap=child_overlap,
        )

        for child_index, child_text in enumerate(children):
            output.append({
                "page_content": child_text,
                "metadata": {
                    "parent_id": parent_index,
                    "child_id": child_index,
                    "parent_content": parent_text,
                },
            })

    return output


def _validate_sizes(chunk_size: int, overlap: int) -> None:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be between 0 and chunk_size - 1")


def chunk_sections_for_strategy(
    sections: Sequence[ExtractedSection],
    strategy: str,
    chunk_size: int = 500,
    overlap: int = 90,
    embedding_provider: EmbeddingProvider | None = None,
    semantic_threshold: float = 0.55,
    parent_size: int = 1000,
    child_size: int = 300,
    child_overlap: int = 50,
) -> list[dict[str, Any]]:
    """
    Chunk extracted document sections with one selected strategy.

    Source section metadata is preserved on every generated chunk.
    """
    supported = {"fixed", "recursive", "semantic", "parent_child"}

    if strategy not in supported:
        raise ValueError(
            f"Unknown strategy {strategy!r}. "
            f"Choose from {sorted(supported)}"
        )

    if strategy == "semantic" and embedding_provider is None:
        raise ValueError(
            "semantic strategy requires an embedding_provider"
        )

    output: list[dict[str, Any]] = []

    for section in sections:
        if strategy == "fixed":
            texts = fixed_size_chunks(
                section.text,
                chunk_size=chunk_size,
                overlap=overlap,
            )
            generated = [
                {"page_content": text, "metadata": {}}
                for text in texts
            ]

        elif strategy == "recursive":
            texts = recursive_chunks(
                section.text,
                chunk_size=chunk_size,
                overlap=overlap,
            )
            generated = [
                {"page_content": text, "metadata": {}}
                for text in texts
            ]

        elif strategy == "semantic":
            texts = semantic_chunks(
                text=section.text,
                embedding_provider=embedding_provider,
                max_chunk_size=chunk_size,
                similarity_threshold=semantic_threshold,
            )
            generated = [
                {"page_content": text, "metadata": {}}
                for text in texts
            ]

        else:
            generated = parent_child_chunks(
                text=section.text,
                parent_size=parent_size,
                child_size=child_size,
                child_overlap=child_overlap,
            )

        for item in generated:
            metadata = section.metadata.copy()
            metadata.update(item["metadata"])

            output.append({
                "page_content": item["page_content"],
                "metadata": metadata,
            })

    for chunk_id, item in enumerate(output):
        item["metadata"]["chunk_id"] = chunk_id
        item["metadata"]["chunk_count"] = len(output)

    return output
