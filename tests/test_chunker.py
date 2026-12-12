
import pytest

from app.ingestion.chunker import chunk_text


def test_small_text_returns_single_chunk():
    chunks = chunk_text(
        text="Short policy text.",
        chunk_size=100,
        overlap=20,
    )

    assert chunks == ["Short policy text."]


def test_empty_text_returns_no_chunks():
    assert chunk_text(
        text="",
        chunk_size=100,
        overlap=20,
    ) == []


def test_character_fallback_respects_overlap():
    chunks = chunk_text(
        text="ABCDEFGHIJ",
        chunk_size=4,
        overlap=1,
    )

    assert chunks == ["ABCD", "DEFG", "GHIJ"]


def test_no_redundant_trailing_chunk():
    chunks = chunk_text(
        text="ABCDEFGHIJ",
        chunk_size=4,
        overlap=1,
    )

    assert chunks[-1] != "J"
    assert "".join(chunks).count("J") == 1


def test_chunks_never_exceed_chunk_size():
    text = "This is a long policy document. " * 30

    chunks = chunk_text(
        text=text,
        chunk_size=50,
        overlap=10,
    )

    assert chunks
    assert all(len(chunk) <= 50 for chunk in chunks)


def test_paragraph_boundaries_are_preserved_when_possible():
    text = (
        "First paragraph contains policy information.\n\n"
        "Second paragraph contains employee information."
    )

    chunks = chunk_text(
        text=text,
        chunk_size=200,
        overlap=20,
    )

    assert chunks == [text]


def test_recursive_split_handles_large_paragraphs():
    text = (
        "First sentence contains useful information. "
        "Second sentence contains more information. "
        "Third sentence contains additional information."
    )

    chunks = chunk_text(
        text=text,
        chunk_size=55,
        overlap=10,
    )

    assert len(chunks) > 1
    assert all(len(chunk) <= 55 for chunk in chunks)


def test_long_unbroken_text_uses_character_fallback():
    text = "A" * 120

    chunks = chunk_text(
        text=text,
        chunk_size=30,
        overlap=5,
    )

    assert len(chunks) > 1
    assert all(len(chunk) <= 30 for chunk in chunks)


def test_zero_overlap_is_supported():
    chunks = chunk_text(
        text="ABCDEFGHIJ",
        chunk_size=4,
        overlap=0,
    )

    assert chunks == ["ABCD", "EFGH", "IJ"]


def test_invalid_chunk_size():
    with pytest.raises(ValueError, match="chunk_size"):
        chunk_text(
            text="Some text",
            chunk_size=0,
            overlap=0,
        )


@pytest.mark.parametrize("overlap", [-1, 5, 10])
def test_invalid_overlap(overlap):
    with pytest.raises(ValueError, match="overlap"):
        chunk_text(
            text="Some text",
            chunk_size=5,
            overlap=overlap,
        )


def test_unicode_text_is_supported():
    text = "Café policy information. " * 10

    chunks = chunk_text(
        text=text,
        chunk_size=30,
        overlap=5,
    )

    assert chunks
    assert all(len(chunk) <= 30 for chunk in chunks)
