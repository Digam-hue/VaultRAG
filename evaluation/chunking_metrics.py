
import re
from collections.abc import Sequence


PassageKey = tuple[str, str]


def tokenize(text: str) -> set[str]:
    return set(re.findall(r"\b\w+\b", text.lower()))


def passage_coverage(
    retrieved_text: str,
    gold_text: str,
) -> float:
    """Fraction of gold-passage words covered by a retrieved chunk."""
    gold_tokens = tokenize(gold_text)
    retrieved_tokens = tokenize(retrieved_text)

    if not gold_tokens:
        return 0.0

    return len(gold_tokens & retrieved_tokens) / len(gold_tokens)


def retrieved_passage_keys(
    retrieved: Sequence[dict],
    gold_passages: list[dict],
    overlap_threshold: float = 0.25,
) -> list[PassageKey]:
    """
    Map new chunk results to old gold passage identities.

    A retrieved chunk can match only a gold passage from the same source.
    Each gold passage is credited at most once in a ranking.
    """
    if not 0.0 < overlap_threshold <= 1.0:
        raise ValueError("overlap_threshold must be between 0 and 1")

    output: list[PassageKey] = []
    matched_gold: set[PassageKey] = set()

    for rank, result in enumerate(retrieved):
        metadata = result.get("metadata") or {}
        source = metadata.get("source")
        text = result.get("page_content", "")

        best_passage = None
        best_coverage = 0.0

        for passage in gold_passages:
            if passage["source"] != source:
                continue
            
            retrieved_section = metadata.get("section_index")
            gold_section = passage.get("section_index")

            if (
                retrieved_section is not None
                and gold_section is not None
                and retrieved_section != gold_section
            ):
                continue
            
            key = (
                str(passage["document_id"]),
                str(passage["chunk_id"]),
            )

            coverage = passage_coverage(
                retrieved_text=text,
                gold_text=passage["page_content"],
            )

            if coverage > best_coverage:
                best_coverage = coverage
                best_passage = key

        if (
            best_passage is not None
            and best_coverage >= overlap_threshold
            and best_passage not in matched_gold
        ):
            output.append(best_passage)
            matched_gold.add(best_passage)
        else:
            # A unique non-relevant key prevents duplicate child chunks
            # from receiving repeated credit for one gold passage.
            chunk_id = metadata.get("chunk_id", rank)
            output.append((
                "__unmatched__",
                f"{source}:{chunk_id}:{rank}",
            ))

    return output
