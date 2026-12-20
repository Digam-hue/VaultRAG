
import numpy as np
import pytest

from app.ingestion.models import ExtractedSection
from evaluation.chunking_strategies import (
    chunk_sections_for_strategy,
    fixed_size_chunks,
    parent_child_chunks,
    recursive_chunks,
    semantic_chunks,
)


class FakeEmbeddingProvider:
    """Deterministic vectors for testing semantic boundaries."""

    def embed_documents(self, texts):
        vectors = []

        for text in texts:
            lowered = text.lower()

            if any(word in lowered for word in ("leave", "vacation", "holiday")):
                vectors.append([1.0, 0.0])
            elif any(word in lowered for word in ("revenue", "budget", "finance")):
                vectors.append([0.0, 1.0])
            else:
                vectors.append([0.7, 0.7])

        return np.asarray(vectors, dtype=np.float32).tolist()


def test_fixed_size_respects_chunk_size():
    text = "A" * 1200

    chunks = fixed_size_chunks(
        text=text,
        chunk_size=200,
        overlap=40,
    )

    assert len(chunks) > 1
    assert all(len(chunk) <= 200 for chunk in chunks)


def test_fixed_size_preserves_overlap():
    chunks = fixed_size_chunks(
        text="ABCDEFGHIJ",
        chunk_size=4,
        overlap=1,
    )

    assert chunks == ["ABCD", "DEFG", "GHIJ"]


def test_recursive_uses_existing_chunker():
    text = (
        "First paragraph contains policy details.\n\n"
        "Second paragraph contains employee details."
    )

    chunks = recursive_chunks(
        text=text,
        chunk_size=100,
        overlap=10,
    )

    assert chunks
    assert all(len(chunk) <= 100 for chunk in chunks)


def test_semantic_chunking_groups_similar_sentences():
    provider = FakeEmbeddingProvider()

    text = (
        "Annual leave supports employee vacation planning. "
        "Holiday balances must be approved by HR. "
        "Revenue performance is reviewed every month. "
        "Finance teams compare revenue against budget."
    )

    chunks = semantic_chunks(
        text=text,
        embedding_provider=provider,
        max_chunk_size=200,
        similarity_threshold=0.8,
    )

    assert len(chunks) == 2
    assert "Annual leave" in chunks[0]
    assert "Holiday balances" in chunks[0]
    assert "Revenue performance" in chunks[1]
    assert "Finance teams" in chunks[1]


def test_semantic_chunking_respects_maximum_size():
    provider = FakeEmbeddingProvider()

    text = (
        "Annual leave supports employee vacation planning. "
        "Holiday balances must be approved by HR. "
        "Revenue performance is reviewed every month."
    )

    chunks = semantic_chunks(
        text=text,
        embedding_provider=provider,
        max_chunk_size=65,
        similarity_threshold=0.5,
    )

    assert chunks
    assert all(len(chunk) <= 65 for chunk in chunks)


def test_semantic_requires_embedding_provider():
    with pytest.raises(ValueError, match="embedding_provider"):
        chunk_sections_for_strategy(
            sections=[
                ExtractedSection(
                    text="Some policy text.",
                    metadata={},
                )
            ],
            strategy="semantic",
        )


def test_parent_child_creates_smaller_children():
    text = (
        "Annual leave policy information for employees. " * 30
    )

    chunks = parent_child_chunks(
        text=text,
        parent_size=300,
        child_size=100,
        child_overlap=20,
    )

    assert chunks
    assert all(len(item["page_content"]) <= 100 for item in chunks)

    for item in chunks:
        assert item["metadata"]["parent_content"]
        assert len(item["metadata"]["parent_content"]) <= 300


def test_parent_child_links_children_to_parent():
    text = "Employee policy information. " * 40

    chunks = parent_child_chunks(
        text=text,
        parent_size=250,
        child_size=100,
        child_overlap=20,
    )

    assert chunks

    parent_ids = {
        item["metadata"]["parent_id"]
        for item in chunks
    }

    assert len(parent_ids) > 1

    for item in chunks:
        assert item["metadata"]["child_id"] >= 0


@pytest.mark.parametrize(
    "strategy",
    ["fixed", "recursive", "semantic", "parent_child"],
)
def test_chunk_sections_preserves_source_metadata(strategy):
    sections = [
        ExtractedSection(
            text="Annual leave policy. " * 30,
            metadata={
                "source": "HR/leave_policy.txt",
                "access_level": "hr",
                "section_index": 0,
            },
        )
    ]

    provider = FakeEmbeddingProvider()

    chunks = chunk_sections_for_strategy(
        sections=sections,
        strategy=strategy,
        chunk_size=150,
        overlap=20,
        embedding_provider=provider,
        parent_size=300,
        child_size=100,
        child_overlap=20,
    )

    assert chunks

    for chunk in chunks:
        assert chunk["metadata"]["source"] == "HR/leave_policy.txt"
        assert chunk["metadata"]["access_level"] == "hr"
        assert isinstance(chunk["metadata"]["chunk_id"], int)
        assert chunk["metadata"]["chunk_count"] == len(chunks)


def test_unknown_strategy_is_rejected():
    sections = [
        ExtractedSection(
            text="Some text.",
            metadata={},
        )
    ]

    with pytest.raises(ValueError, match="Unknown strategy"):
        chunk_sections_for_strategy(
            sections=sections,
            strategy="unknown",
        )


def test_invalid_fixed_chunk_size_is_rejected():
    with pytest.raises(ValueError):
        fixed_size_chunks(
            text="Some text",
            chunk_size=0,
            overlap=0,
        )


def test_invalid_parent_child_sizes_are_rejected():
    with pytest.raises(ValueError, match="child_size"):
        parent_child_chunks(
            text="Some text " * 100,
            parent_size=100,
            child_size=200,
            child_overlap=10,
        )
