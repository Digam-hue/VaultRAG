
import argparse
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from app.embeddings.local_sentence_transformer import (
    LocalSentenceTransformerProvider,
)
from app.ingestion.loader import load_document
from app.security.permissions import get_allowed_access_levels
from app.services.reranking_service import RerankingService

from evaluation.chunking_evaluator import ChunkingEvaluationRunner
from evaluation.chunking_retrieval import (
    ChunkingEvaluationRetrievalService,
)
from evaluation.chunking_strategies import (
    chunk_sections_for_strategy,
)
from evaluation.local_reranker import create_local_reranker


PROJECT_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_DATASET = (
    PROJECT_ROOT
    / "evaluation"
    / "datasets"
    / "vaultrag_gold_eval.json"
)

DEFAULT_CHUNKS = (
    PROJECT_ROOT
    / "evaluation"
    / "indexed_chunks.json"
)

DEFAULT_DOCUMENTS_DIR = PROJECT_ROOT / "data" / "documents"

DEFAULT_OUTPUT_DIR = (
    PROJECT_ROOT
    / "evaluation"
    / "chunking_reports"
)

STRATEGIES = (
    "fixed",
    "recursive",
    "semantic",
    "parent_child",
)


def load_gold_passages(
    dataset: dict,
    exported_chunks: list[dict],
) -> list[dict]:
    """Recover reference passage text using the old gold chunk IDs."""

    chunk_lookup = {}

    for chunk in exported_chunks:
        metadata = chunk.get("metadata") or chunk

        key = (
            str(metadata.get("document_id")),
            str(metadata.get("chunk_id")),
        )

        chunk_lookup[key] = {
            "source": metadata.get("source"),
            "document_id": str(metadata.get("document_id")),
            "chunk_id": str(metadata.get("chunk_id")),
            "access_level": metadata.get("access_level"),
            "page_content": chunk.get("page_content", ""),
            "section_index": metadata.get("section_index"),
        }

    gold_passages = {}
    for query in dataset["queries"]:
        for reference in query["relevant_chunks"]:
            key = (
                str(reference["document_id"]),
                str(reference["chunk_id"]),
            )

            if key not in chunk_lookup:
                raise ValueError(
                    "Gold passage not found in indexed_chunks.json: "
                    f"{key}"
                )

            passage = chunk_lookup[key]

            if not passage["page_content"].strip():
                raise ValueError(f"Gold passage {key} has empty text")

            gold_passages[key] = passage

    return list(gold_passages.values())


def build_source_access_map(dataset: dict) -> dict[str, str]:
    source_access = {}

    for query in dataset["queries"]:
        for reference in query["relevant_chunks"]:
            source = reference["source"]
            access_level = reference["access_level"]

            previous = source_access.get(source)

            if previous is not None and previous != access_level:
                raise ValueError(
                    f"Conflicting access levels for source {source}"
                )

            source_access[source] = access_level

    return source_access


def build_strategy_chunks(
    strategy: str,
    source_access: dict[str, str],
    documents_dir: Path,
    embedding_provider: LocalSentenceTransformerProvider,
    chunk_size: int,
    overlap: int,
     parent_size:int, child_size:int, child_overlap:int
) -> tuple[list[dict], float]:
    """Build an isolated chunk collection for one strategy."""

    chunks = []
    started = time.perf_counter()

    for source, access_level in sorted(source_access.items()):
        file_path = (documents_dir / source).resolve()

        if not file_path.is_relative_to(documents_dir.resolve()):
            raise ValueError(f"Invalid source path: {source}")

        if not file_path.is_file():
            raise FileNotFoundError(
                f"Source document not found: {file_path}"
            )
        from types import SimpleNamespace

        def merge_sections(sections):
            """Join line-level sections into one document-level section."""
            text = "\n".join(s.text for s in sections if s.text.strip())
            metadata = dict(sections[0].metadata)
            metadata.pop("section_index", None)   # see note below
            return [SimpleNamespace(text=text, metadata=metadata)]

        # inside the loop:
        sections = merge_sections(load_document(file_path))
        ### sections = load_document(file_path)

        generated = chunk_sections_for_strategy(
            sections=sections,
            strategy=strategy,
            chunk_size=chunk_size,
            overlap=overlap,
            embedding_provider=embedding_provider,
            semantic_threshold=0.55,
            parent_size=parent_size,
            child_size=child_size,
            child_overlap=child_overlap,
        )

        document_id = hashlib.sha256(
            source.encode("utf-8")
        ).hexdigest()

        for item in generated:
            metadata = item["metadata"]

            metadata.update({
                "source": source,
                "document_id": document_id,
                "access_level": access_level,
                "file_type": file_path.suffix.lower().lstrip("."),
            })

            chunks.append(item)

    elapsed_ms = (time.perf_counter() - started) * 1000

    if not chunks:
        raise ValueError(f"Strategy {strategy} produced no chunks")

    return chunks, elapsed_ms


def approximate_token_count(text: str) -> int:
    """Consistent word/punctuation estimate, not a model tokenizer."""
    return len(re.findall(r"\w+|[^\w\s]", text))


def calculate_chunk_statistics(chunks: list[dict]) -> dict:
    texts = [chunk["page_content"] for chunk in chunks]

    parent_ids = {
        (
            chunk["metadata"].get("source"),
            chunk["metadata"].get("section_index"),
            chunk["metadata"].get("parent_id"),
        )
        for chunk in chunks
        if chunk["metadata"].get("parent_id") is not None
    }

    serialized_size = sum(
        len(
            json.dumps(
                chunk,
                ensure_ascii=False,
            ).encode("utf-8")
        )
        for chunk in chunks
    )

    total_chars = sum(len(text) for text in texts)
    total_tokens = sum(
        approximate_token_count(text)
        for text in texts
    )

    return {
        "chunk_count": len(chunks),
        "parent_count": len(parent_ids),
        "average_chunk_characters": total_chars / len(chunks),
        "total_chunk_characters": total_chars,
        "approximate_token_count": total_tokens,
        "serialized_index_payload_bytes": serialized_size,
    }


def build_markdown_report(results: dict, timestamp: str) -> str:
    lines = [
        "# VaultRAG Chunking Strategy Evaluation",
        "",
        f"- Dataset: `{results['dataset_name']}`",
        f"- Queries: `{results['query_count']}`",
        f"- Run time (UTC): `{timestamp}`",
        f"- Embedding model: `{results['run_config']['embedding_model']}`",
        f"- Reranker: `{results['run_config']['reranker']}`",
        "- External API calls: **None**",
        "",
        "## Chunking efficiency",
        "",
        "| Strategy | Chunks | Avg chars | Approx tokens | Payload bytes |",
        "|---|---:|---:|---:|---:|",
    ]

    for strategy, result in results["strategies"].items():
        stats = result["chunk_statistics"]

        lines.append(
            f"| {strategy} "
            f"| {stats['chunk_count']} "
            f"| {stats['average_chunk_characters']:.1f} "
            f"| {stats['approximate_token_count']} "
            f"| {stats['serialized_index_payload_bytes']} |"
        )

    # --- UPDATED RETRIEVAL COMPARISON SECTION ---
    lines.extend([
        "",
        "## Retrieval comparison",
        "",
        "| Strategy | Method | Hit@1 | Recall@5 | MRR@5 | Fact Hit@1 | Fact Recall@5 | Fact MRR@5 |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ])

    for strategy, result in results["strategies"].items():
        for method in result["evaluation"]["methods"]:
            m = result["evaluation"]["overall"][method]
            lines.append(
                f"| {strategy} | {method} "
                f"| {m.get('hit_rate@1', 0):.4f} "
                f"| {m.get('recall@5', 0):.4f} "
                f"| {m.get('mrr@5', 0):.4f} "
                f"| {m.get('fact_hit_rate@1', 0):.4f} "
                f"| {m.get('fact_recall@5', 0):.4f} "
                f"| {m.get('fact_mrr@5', 0):.4f} |"
            )
    # --------------------------------------------

    lines.extend([
        "",
        "## Latency",
        "",
        "| Strategy | Chunking ms | Index build ms | Avg query ms | Avg rerank ms |",
        "|---|---:|---:|---:|---:|",
    ])

    for strategy, result in results["strategies"].items():
        latency = result["evaluation"]["latency_summary"]

        lines.append(
            f"| {strategy} "
            f"| {result['chunking_time_ms']:.2f} "
            f"| {result['index_build_time_ms']:.2f} "
            f"| {latency['average_query_latency_ms']:.2f} "
            f"| {latency['average_rerank_latency_ms']:.2f} |"
        )

    lines.extend([
        "",
        "## Evaluation notes",
        "",
        "- All strategies use the same 30 questions and gold passages.",
        "- The same local embedding model is used for all strategies.",
        "- The same retrieval and reranking configuration is used.",
        "- Parent-child retrieves child chunks and retains parent context.",
        "- Two relevance measures: lexical coverage of the old gold passage "
        "(biased toward large chunks) and key-fact containment (fact_*). "
        "factp_* also searches the parent context.",        "- Approximate token counts are estimates, not tokenizer measurements.",
        "- Payload bytes are serialized in-memory estimates, not Chroma disk size.",
        "- Retrieval metrics do not measure generated answer faithfulness.",
        "",
        "## Interpretation",
        "",
        "Compare retrieval quality together with chunk count, index payload "
        "and latency. A higher recall score alone does not establish that a "
        "strategy is the best production choice.",
        "",
    ])

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare four VaultRAG chunking strategies locally."
    )

    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS)
    parser.add_argument(
        "--documents-dir",
        type=Path,
        default=DEFAULT_DOCUMENTS_DIR,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
    )
    parser.add_argument("--chunk-size", type=int, default=500)
    parser.add_argument("--overlap", type=int, default=90)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--candidate-k", type=int, default=20)
    parser.add_argument("--embedding-batch-size", type=int, default=8)
    parser.add_argument(
        "--reranker",
        choices=["none", "flashrank", "tinybert", "minilm-l6"],
        default="flashrank",
    )
    parser.add_argument("--parent-size", type=int, default=1000)
    parser.add_argument("--child-size", type=int, default=300)
    parser.add_argument("--child-overlap", type=int, default=50)
    parser.add_argument(
        "--key-facts", type=Path,
        default=PROJECT_ROOT / "evaluation" / "datasets" / "key_facts.json",
    )
    parser.add_argument("--semantic-threshold", type=float, default=0.55)

    args = parser.parse_args()

    if args.chunk_size <= 0:
        raise ValueError("--chunk-size must be greater than zero")

    if args.overlap < 0 or args.overlap >= args.chunk_size:
        raise ValueError("--overlap must be smaller than --chunk-size")

    if args.top_k <= 0 or args.top_k > 20:
        raise ValueError("--top-k must be between 1 and 20")

    if args.candidate_k < args.top_k:
        raise ValueError("--candidate-k must be >= --top-k")

    for path in (args.dataset, args.chunks):
        if not path.is_file():
            raise FileNotFoundError(path)

    args.documents_dir = args.documents_dir.resolve()

    if not args.documents_dir.is_dir():
        raise FileNotFoundError(args.documents_dir)

    dataset = json.loads(
        args.dataset.read_text(encoding="utf-8")
    )

    exported_chunks = json.loads(
        args.chunks.read_text(encoding="utf-8")
    )

    gold_passages = load_gold_passages(
        dataset=dataset,
        exported_chunks=exported_chunks,
    )

    source_access = build_source_access_map(dataset)

    print("Loading one shared local embedding model...")
    embedding_provider = LocalSentenceTransformerProvider(
        batch_size=args.embedding_batch_size,
    )

    reranking_service = None

    if args.reranker != "none":
        print(f"Loading local reranker: {args.reranker}")
        reranker = create_local_reranker(
            provider=args.reranker,
            batch_size=8,
        )
        reranking_service = RerankingService(
            provider=reranker,
        )

    results = {
        "dataset_name": dataset["dataset_name"],
        "query_count": dataset["query_count"],
        "run_config": {
            "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
            "reranker": args.reranker,
            "top_k": args.top_k,
            "candidate_k": args.candidate_k,
            "chunk_size": args.chunk_size,
            "overlap": args.overlap,
            "semantic_threshold": 0.55,
            "parent_size": 1000,
            "child_size": 300,
            "child_overlap": 50,
            "device": "cpu",
            "external_api_calls": False,
        },
        "strategies": {},
    }

    for strategy in STRATEGIES:
        print(f"\n{'=' * 60}")
        print(f"Running strategy: {strategy}")
        print(f"{'=' * 60}")

        chunks, chunking_time_ms = build_strategy_chunks(
            strategy=strategy,
            source_access=source_access,
            documents_dir=args.documents_dir,
            embedding_provider=embedding_provider,
            chunk_size=args.chunk_size,
            overlap=args.overlap,
            parent_size=args.parent_size,
            child_size=args.child_size,
            child_overlap=args.child_overlap,
        )

        chunk_statistics = calculate_chunk_statistics(chunks)
        avg = chunk_statistics["average_chunk_characters"]
        if strategy in ("fixed", "recursive") and avg < 0.3 * args.chunk_size:
            print(
                f"WARNING: {strategy} average chunk is {avg:.0f} chars with "
                f"chunk_size={args.chunk_size}. Sections are probably pre-split."
            )
        print(f"Generated chunks: {chunk_statistics['chunk_count']}")

        index_started = time.perf_counter()

        retrieval_service = ChunkingEvaluationRetrievalService(
            chunks=chunks,
            batch_size=args.embedding_batch_size,
            reranking_service=reranking_service,
            rerank_candidate_k=args.candidate_k,
            embedding_provider=embedding_provider,
        )

        index_build_time_ms = (
            time.perf_counter() - index_started
        ) * 1000
        key_facts = json.loads(args.key_facts.read_text(encoding="utf-8"))
        missing = {q["query_id"] for q in dataset["queries"]} - key_facts.keys()
        if missing:
            raise ValueError(f"key_facts missing: {sorted(missing)}")
        
        evaluator = ChunkingEvaluationRunner(
            retrieval_service=retrieval_service,
            access_resolver=get_allowed_access_levels,
            gold_passages=gold_passages,
            overlap_threshold=0.25,
            key_facts=key_facts,
        )

        evaluation = evaluator.run(
            dataset=dataset,
            top_k=args.top_k,
        )

        results["strategies"][strategy] = {
            "chunk_statistics": chunk_statistics,
            "chunking_time_ms": chunking_time_ms,
            "index_build_time_ms": index_build_time_ms,
            "evaluation": evaluation,
        }

        print("Hybrid Recall@5:",
              evaluation["overall"]["hybrid"]["recall@5"])
        print("Hybrid MRR@5:",
              evaluation["overall"]["hybrid"]["mrr@5"])

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%d_%H%M%S"
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)

    json_path = args.output_dir / f"chunking_{timestamp}.json"
    markdown_path = args.output_dir / f"chunking_{timestamp}.md"

    json_path.write_text(
        json.dumps(results, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    markdown_path.write_text(
        build_markdown_report(results, timestamp),
        encoding="utf-8",
    )

    print("\nChunking experiment completed.")
    print(f"JSON report: {json_path}")
    print(f"Markdown report: {markdown_path}")


if __name__ == "__main__":
    main()
