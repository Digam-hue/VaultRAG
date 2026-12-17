
from collections.abc import Sequence


DEFAULT_SEPARATORS: tuple[str, ...] = (
    "\n\n",
    "\n",
    ". ",
    " ",
    "",
)


def _split_with_separator(text: str, separator: str) -> list[str]:
    """Split text while retaining each separator in the preceding piece."""
    if not separator:
        return list(text)

    parts = text.split(separator)

    splits = [
        part + separator
        for part in parts[:-1]
    ]

    if parts[-1]:
        splits.append(parts[-1])

    return splits


def _recursive_split(
    text: str,
    separators: Sequence[str],
    chunk_size: int,
) -> list[str]:
    """Recursively split oversized text using progressively finer separators."""
    if not text:
        return []

    if len(text) <= chunk_size:
        return [text]

    if not separators:
        # Defensive fallback. Normally the empty-string separator handles this.
        return [
            text[start:start + chunk_size]
            for start in range(0, len(text), chunk_size)
        ]

    separator_index = next(
        (
            index
            for index, separator in enumerate(separators)
            if separator == "" or separator in text
        ),
        None,
    )

    if separator_index is None:
        # No remaining separator was found.
        return [
            text[start:start + chunk_size]
            for start in range(0, len(text), chunk_size)
        ]

    separator = separators[separator_index]
    remaining_separators = separators[separator_index + 1:]

    pieces = _split_with_separator(text, separator)

    final_pieces: list[str] = []

    for piece in pieces:
        if not piece:
            continue

        if len(piece) <= chunk_size:
            final_pieces.append(piece)
        else:
            final_pieces.extend(
                _recursive_split(
                    text=piece,
                    separators=remaining_separators,
                    chunk_size=chunk_size,
                )
            )

    return final_pieces


def _merge_pieces(
    pieces: list[str],
    chunk_size: int,
    overlap: int,
) -> list[str]:
    """Merge pieces into bounded chunks, retaining a small overlap."""
    chunks: list[str] = []
    current: list[str] = []
    current_length = 0

    for piece in pieces:
        piece_length = len(piece)

        if piece_length > chunk_size:
            raise ValueError(
                "Internal splitting error: a piece exceeds chunk_size"
            )

        if current_length + piece_length <= chunk_size:
            current.append(piece)
            current_length += piece_length
            continue

        # Emit the current chunk before starting the next one.
        if current:
            chunks.append("".join(current))

        # Retain the most recent pieces for overlap. Remove older pieces
        # until both the overlap target and the next chunk's size are valid.
        while current and (
            current_length > overlap
            or current_length + piece_length > chunk_size
        ):
            removed = current.pop(0)
            current_length -= len(removed)

        current.append(piece)
        current_length += piece_length

    if current:
        final_chunk = "".join(current)

        # Avoid emitting an identical chunk twice.
        if not chunks or chunks[-1] != final_chunk:
            chunks.append(final_chunk)

    return chunks


def chunk_text(
    text: str,
    chunk_size: int,
    overlap: int,
) -> list[str]:
    """
    Recursively split text into chunks.

    chunk_size and overlap are measured in Python characters, not tokens.
    Semantic separators are preferred, with character splitting as fallback.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "overlap must be between 0 and chunk_size - 1"
        )

    if not text:
        return []

    pieces = _recursive_split(
        text=text,
        separators=DEFAULT_SEPARATORS,
        chunk_size=chunk_size,
    )

    chunks = _merge_pieces(
        pieces=pieces,
        chunk_size=chunk_size,
        overlap=overlap,
    )

    return [chunk for chunk in chunks if chunk]



def chunk_sections(
    sections,
    chunk_size: int,
    overlap: int,
) -> list[tuple[str, dict]]:
    """
    Chunk each extracted section independently.

    Every output chunk inherits the metadata of its source section.
    Chunks never cross page, slide, paragraph or table-row boundaries.
    """

    chunked_sections = []

    for section in sections:
        chunks = chunk_text(
            text=section.text,
            chunk_size=chunk_size,
            overlap=overlap,
        )

        for chunk in chunks:
            chunked_sections.append(
                (
                    chunk,
                    section.metadata.copy(),
                )
            )

    return chunked_sections
