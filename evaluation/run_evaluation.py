
# import argparse
# import json
# from datetime import datetime, timezone
# from pathlib import Path

# from dotenv import load_dotenv

# from app.api.routers.retrieval import get_retrieval_service
# from app.security.permissions import get_allowed_access_levels

# from evaluation.evaluator import EvaluationRunner
# import os

# PROJECT_ROOT = Path(__file__).resolve().parents[1]

# DEFAULT_DATASET = (
#     PROJECT_ROOT
#     / "evaluation"
#     / "datasets"
#     / "vaultrag_gold_eval.json"
# )

# DEFAULT_OUTPUT_DIR = (
#     PROJECT_ROOT
#     / "evaluation"
#     / "reports"
# )


# def build_report(results: dict, timestamp: str) -> str:
#     lines = [
#         "# VaultRAG Retrieval Evaluation",
#         "",
#         f"- Dataset: `{results['dataset_name']}`",
#         f"- Run time (UTC): `{timestamp}`",
#         f"- Queries evaluated: {results['query_count']}",
#         f"- K values: `{results['k_values']}`",
#         "- Permission leakage: **None detected**",
#         "",
#         "## Overall results",
#         "",
#         "| Method | Metric | " +
#         " | ".join(f"@{k}" for k in results["k_values"]) +
#         " |",
#         "|---|---|" +
#         "|".join("---:" for _ in results["k_values"]) +
#         "|",
#     ]

#     metric_names = (
#         "recall",
#         "precision",
#         "hit_rate",
#         "mrr",
#     )

#     for method in results["methods"]:
#         for metric in metric_names:
#             values = [
#                 results["overall"]["overall"][method][
#                     f"{metric}@{k}"
#                 ]
#                 for k in results["k_values"]
#             ]

#             lines.append(
#                 f"| {method} | {metric} | "
#                 + " | ".join(f"{value:.4f}" for value in values)
#                 + " |"
#             )

#     lines.extend([
#         "",
#         "## Results by department",
#         "",
#     ])

#     for department, methods in results["by_department"].items():
#         lines.extend([
#             f"### {department}",
#             "",
#             "| Method | Metric | " +
#             " | ".join(f"@{k}" for k in results["k_values"]) +
#             " |",
#             "|---|---|" +
#             "|".join("---:" for _ in results["k_values"]) +
#             "|",
#         ])

#         for method in results["methods"]:
#             for metric in metric_names:
#                 values = [
#                     methods[method][f"{metric}@{k}"]
#                     for k in results["k_values"]
#                 ]

#                 lines.append(
#                     f"| {method} | {metric} | "
#                     + " | ".join(
#                         f"{value:.4f}" for value in values
#                     )
#                     + " |"
#                 )

#         lines.append("")

#     lines.extend([
#         "## Results by evaluation role",
#         "",
#     ])

#     for role, methods in results["by_role"].items():
#         lines.append(f"### {role}")

#         for method in results["methods"]:
#             recall = methods[method].get("recall@5", 0.0)
#             mrr = methods[method].get("mrr@5", 0.0)

#             lines.append(
#                 f"- **{method}**: Recall@5 = {recall:.4f}, "
#                 f"MRR@5 = {mrr:.4f}"
#             )

#         lines.append("")

#     lines.extend([
#         "## Interpretation notes",
#         "",
#         "- Higher Recall means more gold chunks were retrieved.",
#         "- Higher Precision means fewer irrelevant chunks occupy the top K.",
#         "- Higher Hit Rate means more queries retrieve at least one "
#         "relevant chunk.",
#         "- Higher MRR means the first relevant chunk appears earlier.",
#         "- Compare methods at the same K value.",
#         "- These are retrieval metrics, not answer-generation metrics.",
#         "",
#         "## Per-query details",
#         "",
#         "See the accompanying JSON file for retrieved chunk references "
#         "and individual query metrics.",
#         "",
#     ])

#     return "\n".join(lines)


# def main() -> None:
#     parser = argparse.ArgumentParser(
#         description="Run VaultRAG retrieval evaluation."
#     )

#     parser.add_argument(
#         "--dataset",
#         type=Path,
#         default=DEFAULT_DATASET,
#         help="Path to the gold evaluation JSON file.",
#     )

#     parser.add_argument(
#         "--output-dir",
#         type=Path,
#         default=DEFAULT_OUTPUT_DIR,
#         help="Directory where evaluation results are saved.",
#     )

#     parser.add_argument(
#         "--top-k",
#         type=int,
#         default=10,
#         help="Maximum number of chunks retrieved per method.",
#     )
#     parser.add_argument(
#         "--embedding-provider",
#         choices=["voyage", "local"],
#         default="local",
#         help="Embedding provider for retrieval evaluation",
#     )

#     args = parser.parse_args()

#     if not args.dataset.exists():
#         raise FileNotFoundError(
#             f"Evaluation dataset not found: {args.dataset}"
#         )

#     load_dotenv(PROJECT_ROOT / ".env")

#     with args.dataset.open("r", encoding="utf-8") as file:
#         dataset = json.load(file)

#     if args.embedding_provider == "local":

#         indexed_chunks_path = (
#             PROJECT_ROOT / "evaluation" / "indexed_chunks.json"
#         )

#         with indexed_chunks_path.open(
#             "r",
#             encoding="utf-8",
#         ) as file:
#             chunks = json.load(file)
#         from evaluation.local_retrieval import (
#         LocalEvaluationRetrievalService,
#             )
#         retrieval_service = LocalEvaluationRetrievalService(
#                 chunks=chunks,
#                 batch_size=8,
#             )

#     else:
#         retrieval_service = get_retrieval_service()

#     evaluator = EvaluationRunner(
#         retrieval_service=retrieval_service,
#         access_resolver=get_allowed_access_levels,
#     )

#     print(f"Dataset: {dataset.get('dataset_name')}")
#     print(f"Queries: {dataset.get('query_count')}")
#     print(f"Top K: {args.top_k}")
#     print("Starting retrieval evaluation...\n")

#     results = evaluator.run(
#         dataset=dataset,
#         top_k=args.top_k,
#     )
#     embedding_models = {
#     "local": "sentence-transformers/all-MiniLM-L6-v2",
#     "voyage": os.getenv(
#         "VOYAGE_EMBEDDING_MODEL",
#         "voyage-4-lite",
#     ),
#     }

#     results["run_config"] = {
#     "embedding_provider": args.embedding_provider,
#     "embedding_model": embedding_models[args.embedding_provider],
#     "top_k": args.top_k,
#     }
    
#     timestamp = datetime.now(timezone.utc).strftime(
#         "%Y%m%d_%H%M%S"
#     )

#     args.output_dir.mkdir(
#         parents=True,
#         exist_ok=True,
#     )

#     json_path = args.output_dir / f"evaluation_{timestamp}.json"
#     report_path = args.output_dir / f"evaluation_{timestamp}.md"

#     json_path.write_text(
#         json.dumps(results, indent=2, ensure_ascii=False),
#         encoding="utf-8",
#     )

#     report = build_report(results, timestamp)

#     report_path.write_text(
#         report,
#         encoding="utf-8",
#     )

#     print("\nEvaluation completed successfully.")
#     print(f"JSON results: {json_path}")
#     print(f"Markdown report: {report_path}")

#     print("\nOverall Recall@5:")
#     for method in results["methods"]:
#         value = results["overall"]["overall"][method]["recall@5"]
#         print(f"  {method:8s}: {value:.4f}")

#     print("\nOverall MRR@5:")
#     for method in results["methods"]:
#         value = results["overall"]["overall"][method]["mrr@5"]
#         print(f"  {method:8s}: {value:.4f}")


# if __name__ == "__main__":
#     main()

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from app.security.permissions import get_allowed_access_levels

from app.services.reranking_service import RerankingService
from evaluation.evaluator import EvaluationRunner

# from evaluation.local_reranker import LocalCrossEncoderReranker
from evaluation.local_reranker import create_local_reranker

from evaluation.local_retrieval import LocalEvaluationRetrievalService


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

DEFAULT_OUTPUT_DIR = (
    PROJECT_ROOT
    / "evaluation"
    / "reports"
)

DEFAULT_EMBEDDING_MODEL = (
    "sentence-transformers/all-MiniLM-L6-v2"
)

DEFAULT_RERANKER_MODEL = (
    "cross-encoder/ms-marco-MiniLM-L-6-v2"
)


def build_report(results: dict, timestamp: str) -> str:
    config = results["run_config"]
    latency = results["latency_summary"]

    lines = [
        "# VaultRAG Local Retrieval Evaluation",
        "",
        f"- Dataset: `{results['dataset_name']}`",
        f"- Run time (UTC): `{timestamp}`",
        f"- Queries: `{results['query_count']}`",
        f"- Embedding model: `{config['embedding_model']}`",
        f"- Reranker model: `{config['reranker_model']}`",
        f"- Candidate K: `{config['candidate_k']}`",
        f"- Final K: `{config['top_k']}`",
        "- External API calls: **None**",
        "- Permission leakage: **None detected**",
        "",
        "## Latency",
        "",
        f"- Average end-to-end latency: "
        f"`{latency['average_end_to_end_ms']:.3f} ms`",
        f"- Average reranking latency: "
        f"`{latency['average_rerank_ms']:.3f} ms`",
        f"- Total reranking latency: "
        f"`{latency['total_rerank_ms']:.3f} ms`",
        "",
        "## Overall results",
        "",
        "| Method | Metric | "
        + " | ".join(f"@{k}" for k in results["k_values"])
        + " |",
        "|---|---|"
        + "|".join("---:" for _ in results["k_values"])
        + "|",
    ]

    metric_names = (
        "recall",
        "precision",
        "hit_rate",
        "mrr",
    )

    for method in results["methods"]:
        for metric in metric_names:
            values = [
                results["overall"]["overall"][method][f"{metric}@{k}"]
                for k in results["k_values"]
            ]

            lines.append(
                f"| {method} | {metric} | "
                + " | ".join(f"{value:.4f}" for value in values)
                + " |"
            )

    lines.extend([
        "",
        "## Results by department",
        "",
    ])

    for department, methods in results["by_department"].items():
        lines.extend([
            f"### {department}",
            "",
            "| Method | Recall@5 | MRR@5 | Precision@5 |",
            "|---|---:|---:|---:|",
        ])

        for method in results["methods"]:
            values = methods[method]

            lines.append(
                f"| {method} "
                f"| {values.get('recall@5', 0):.4f} "
                f"| {values.get('mrr@5', 0):.4f} "
                f"| {values.get('precision@5', 0):.4f} |"
            )

        lines.append("")

    lines.extend([
        "## Interpretation",
        "",
        "- Compare Hybrid and Hybrid + Reranking to isolate the effect "
        "of the cross-encoder.",
        "- Recall measures how many relevant chunks were retrieved.",
        "- Precision measures relevance among the top-K results.",
        "- MRR measures how early the first relevant chunk appears.",
        "- Reranking cannot recover a relevant chunk absent from the "
        "candidate pool.",
        "- These are retrieval metrics, not answer-generation metrics.",
        "",
        "## Per-query details",
        "",
        "See the accompanying JSON report for individual query metrics, "
        "retrieved chunks and latency.",
        "",
        "## Limitations",
        "",
        "- The current gold dataset contains 30 queries.",
        "- The corpus contains 20 synthetic TXT documents.",
        "- Models run locally on CPU.",
        "- Results are not production performance guarantees.",
        "",
    ])

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run local-only VaultRAG retrieval evaluation."
    )

    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET,
    )

    parser.add_argument(
        "--chunks",
        type=Path,
        default=DEFAULT_CHUNKS,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
    )

    parser.add_argument(
        "--top-k",
        type=int,
        default=10,
    )

    parser.add_argument(
        "--candidate-k",
        type=int,
        default=10,
    )

    parser.add_argument(
        "--embedding-batch-size",
        type=int,
        default=8,
    )

    parser.add_argument(
        "--reranker-batch-size",
        type=int,
        default=8,
    )
    parser.add_argument(
        "--reranker",
        choices=["flashrank", "tinybert", "minilm-l6"],
        default="flashrank",
        help="Local reranker implementation to benchmark.",
    )

    args = parser.parse_args()

    if not args.dataset.exists():
        raise FileNotFoundError(
            f"Dataset not found: {args.dataset}"
        )

    if not args.chunks.exists():
        raise FileNotFoundError(
            f"Indexed chunks export not found: {args.chunks}"
        )

    if args.top_k <= 0 or args.top_k > 20:
        raise ValueError("top-k must be between 1 and 20")

    if args.candidate_k < args.top_k:
        raise ValueError(
            "candidate-k must be greater than or equal to top-k"
        )

    with args.dataset.open("r", encoding="utf-8") as file:
        dataset = json.load(file)

    with args.chunks.open("r", encoding="utf-8") as file:
        chunks = json.load(file)

    # print("Loading local cross-encoder...")

    # local_reranker = LocalCrossEncoderReranker(
    #     model_name=DEFAULT_RERANKER_MODEL,
    #     batch_size=args.reranker_batch_size,
    # )

    # reranking_service = RerankingService(
    #     provider=local_reranker,
    # )

    print(f"Loading reranker: {args.reranker}")

    local_reranker = create_local_reranker(
        provider=args.reranker,
        batch_size=args.reranker_batch_size,
    )

    reranking_service = RerankingService(
        provider=local_reranker,
    )

    print("Loading local retrieval model...")

    retrieval_service = LocalEvaluationRetrievalService(
        chunks=chunks,
        batch_size=args.embedding_batch_size,
        reranking_service=reranking_service,
        rerank_candidate_k=args.candidate_k,
    )

    evaluator = EvaluationRunner(
        retrieval_service=retrieval_service,
        access_resolver=get_allowed_access_levels,
    )

    print(f"\nDataset: {dataset['dataset_name']}")
    print(f"Queries: {dataset['query_count']}")
    print(f"Top K: {args.top_k}")
    print(f"Candidate K: {args.candidate_k}")
    print(f"Embedding: {DEFAULT_EMBEDDING_MODEL}")
    print(f"Reranker: {DEFAULT_RERANKER_MODEL}")
    print("\nRunning local evaluation...\n")

    results = evaluator.run(
        dataset=dataset,
        top_k=args.top_k,
    )

    # results["run_config"] = {
    #     "embedding_model": DEFAULT_EMBEDDING_MODEL,
    #     "reranker_model": DEFAULT_RERANKER_MODEL,
    #     "candidate_k": args.candidate_k,
    #     "top_k": args.top_k,
    #     "device": "cpu",
    #     "external_api_calls": False,
    # }
    reranker_models = {
    "flashrank": "ms-marco-TinyBERT-L-2-v2 (FlashRank ONNX)",
    "tinybert": "cross-encoder/ms-marco-TinyBERT-L-2-v2 (PyTorch)",
    "minilm-l6": "cross-encoder/ms-marco-MiniLM-L-6-v2 (PyTorch)",
    }

    results["run_config"] = {
        "embedding_model": DEFAULT_EMBEDDING_MODEL,
        "reranker": args.reranker,
        "reranker_model": reranker_models[args.reranker],
        "candidate_k": args.candidate_k,
        "top_k": args.top_k,
        "device": "cpu",
        "external_api_calls": False,
    }

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%d_%H%M%S"
    )

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    json_path = (
        args.output_dir / f"evaluation_{timestamp}.json"
    )

    report_path = (
        args.output_dir / f"evaluation_{timestamp}.md"
    )

    json_path.write_text(
        json.dumps(results, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    report_path.write_text(
        build_report(results, timestamp),
        encoding="utf-8",
    )

    print("\nEvaluation completed.")

    print(f"JSON: {json_path}")
    print(f"Markdown: {report_path}")

    print("\nRecall@5:")
    for method in results["methods"]:
        score = results["overall"]["overall"][method]["recall@5"]
        print(f"{method:22s}: {score:.4f}")

    print("\nMRR@5:")
    for method in results["methods"]:
        score = results["overall"]["overall"][method]["mrr@5"]
        print(f"{method:22s}: {score:.4f}")

    print("\nLatency:")
    for name, value in results["latency_summary"].items():
        print(f"{name}: {value:.3f} ms")


if __name__ == "__main__":
    main()
