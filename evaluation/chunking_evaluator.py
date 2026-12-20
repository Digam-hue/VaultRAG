from collections import defaultdict
from collections.abc import Callable, Sequence
import time

from evaluation.chunking_metrics import fact_metrics, retrieved_passage_keys
from evaluation.metrics import calculate_all_metrics

K_VALUES = (1, 3, 5, 10)


class ChunkingEvaluationRunner:
    def __init__(
        self,
        retrieval_service,
        access_resolver: Callable,
        gold_passages: list[dict],
        overlap_threshold: float = 0.25,
        key_facts: dict | None = None,
    ) -> None:
        self.retrieval_service = retrieval_service
        self.access_resolver = access_resolver
        self.gold_passages = gold_passages
        self.overlap_threshold = overlap_threshold
        self.key_facts = key_facts

    @staticmethod
    def _check_access(
        results: list[dict],
        allowed_levels: Sequence[str] | None,
        query_id: str,
        method: str,
    ) -> None:
        if allowed_levels is None:
            return

        for result in results:
            metadata = result.get("metadata") or {}
            level = metadata.get("access_level")

            if level not in allowed_levels:
                raise PermissionError(
                    f"Permission leakage in {query_id} "
                    f"({method}): {level!r}"
                )

    @staticmethod
    def _aggregate(records: list[dict], methods: list[str]) -> dict:
        output = {}

        for method in methods:
            metric_names = records[0]["methods"][method]["metrics"]
            output[method] = {}

            for metric_name in metric_names:
                values = [
                    record["methods"][method]["metrics"][metric_name]
                    for record in records
                ]

                output[method][metric_name] = (
                    sum(values) / len(values)
                )

        return output

    def run(
        self,
        dataset: dict,
        top_k: int = 10,
    ) -> dict:
        if top_k <= 0 or top_k > 20:
            raise ValueError("top_k must be between 1 and 20")

        if not dataset.get("queries"):
            raise ValueError("Dataset contains no queries")

        k_values = tuple(k for k in K_VALUES if k <= top_k)

        records = []
        total_latency_ms = 0.0
        total_rerank_latency_ms = 0.0

        for query in dataset["queries"]:
            query_id = query["query_id"]
            allowed_levels = self.access_resolver(
                query["evaluation_role"]
            )

            relevant = {
                (
                    str(item["document_id"]),
                    str(item["chunk_id"]),
                )
                for item in query["relevant_chunks"]
            }

            query_gold_passages = [
                passage
                for passage in self.gold_passages
                if (
                    str(passage["document_id"]),
                    str(passage["chunk_id"]),
                ) in relevant
            ]

            if len(query_gold_passages) != len(relevant):
                raise ValueError(
                    f"{query_id}: could not load all gold passage texts"
                )

            started = time.perf_counter()

            retrieval_output = self.retrieval_service.hybrid_search(
                question=query["query"],
                top_k=top_k,
                allowed_access_levels=allowed_levels,
            )

            total_latency_ms += (
                time.perf_counter() - started
            ) * 1000

            total_rerank_latency_ms += retrieval_output.get(
                "rerank_latency_ms",
                0.0,
            )

            method_results = {
                "vector": retrieval_output["vector_results"],
                "bm25": retrieval_output["bm25_results"],
                "hybrid": retrieval_output["candidate_results"],
            }

            if retrieval_output.get("reranked"):
                method_results["hybrid_reranked"] = (
                    retrieval_output["fused_results"]
                )

            evaluated_methods = {}

            for method, results in method_results.items():
                self._check_access(
                    results=results,
                    allowed_levels=allowed_levels,
                    query_id=query_id,
                    method=method,
                )

                retrieved_keys = retrieved_passage_keys(
                    retrieved=results,
                    gold_passages=query_gold_passages,
                    overlap_threshold=self.overlap_threshold,
                )

                metrics = {}

                for k in k_values:
                    metrics.update(
                        calculate_all_metrics(
                            retrieved=retrieved_keys,
                            relevant=relevant,
                            k=k,
                        )
                    )

                # --- MOVED KEY_FACTS EVALUATION HERE ---
                if self.key_facts is not None:
                    groups = self.key_facts[query_id]
                    metrics.update(fact_metrics(results, groups, k_values, "fact"))
                    metrics.update(
                        fact_metrics(results, groups, k_values, "factp", include_parent=True)
                    )
                # ---------------------------------------

                evaluated_methods[method] = {
                    "metrics": metrics,
                    "retrieved_chunks": [
                        {
                            "source": result["metadata"].get("source"),
                            "chunk_id": result["metadata"].get("chunk_id"),
                            "access_level": result["metadata"].get(
                                "access_level"
                            ),
                            "parent_id": result["metadata"].get("parent_id"),
                            "page_content": result["page_content"],
                            "parent_content": result["metadata"].get(
                                "parent_content"
                            ),
                        }
                        for result in results
                    ],
                    "retrieved_count": len(results),
                }

            records.append({
                "query_id": query_id,
                "department": query["department"],
                "evaluation_role": query["evaluation_role"],
                "query": query["query"],
                "expected_answer": query["expected_answer"],
                "methods": evaluated_methods,
            })

        methods = list(records[0]["methods"])

        by_department = defaultdict(list)

        for record in records:
            by_department[record["department"]].append(record)

        return {
            "dataset_name": dataset["dataset_name"],
            "query_count": len(records),
            "k_values": list(k_values),
            "methods": methods,
            "overall": self._aggregate(records, methods),
            "by_department": {
                department: self._aggregate(items, methods)
                for department, items in by_department.items()
            },
            "latency_summary": {
                "average_query_latency_ms": (
                    total_latency_ms / len(records)
                ),
                "total_query_latency_ms": total_latency_ms,
                "average_rerank_latency_ms": (
                    total_rerank_latency_ms / len(records)
                ),
                "total_rerank_latency_ms": total_rerank_latency_ms,
            },
            "records": records,
        }
