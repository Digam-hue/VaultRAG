# from collections import defaultdict
# from collections.abc import Callable
# from typing import Any

# # from app.services.retrieval_service import RetrievalService#change to another protocol
# from evaluation.metrics import calculate_all_metrics

# ChunkKey = tuple[str, str]

# K_VALUES = (1, 3, 5, 10)

# METHODS = ("vector", "bm25", "hybrid")

# from typing import Protocol


# class RetrievalServiceProtocol(Protocol):
#     def hybrid_search(
#         self,
#         question: str,
#         top_k: int = 5,
#         allowed_access_levels=None,
#     ) -> dict:
#         ...

# class EvaluationRunner:
#     """Evaluate retrieval methods against a gold-standard dataset."""

#     def __init__(
#         self,
#         retrieval_service: RetrievalServiceProtocol,#RetrievalService,
#         access_resolver: Callable[[str], Any],
#     ) -> None:
#         self.retrieval_service = retrieval_service
#         self.access_resolver = access_resolver

#     @staticmethod
#     def _chunk_key(metadata: dict) -> ChunkKey:
#         document_id = metadata.get("document_id")
#         chunk_id = metadata.get("chunk_id")

#         if document_id is None or chunk_id is None:
#             raise ValueError(
#                 "Retrieved chunk is missing document_id or chunk_id"
#             )

#         return str(document_id), str(chunk_id)

#     @classmethod
#     def _relevant_keys(cls, query: dict) -> set[ChunkKey]:
#         relevant = set()

#         for chunk in query["relevant_chunks"]:
#             relevant.add(
#                 (
#                     str(chunk["document_id"]),
#                     str(chunk["chunk_id"]),
#                 )
#             )

#         if not relevant:
#             raise ValueError(
#                 f"Query {query['query_id']} has no relevant chunks"
#             )

#         return relevant

#     def _validate_dataset(self, dataset: dict) -> None:
#         queries = dataset.get("queries")

#         if not isinstance(queries, list) or not queries:
#             raise ValueError("Dataset must contain a non-empty queries list")

#         declared_count = dataset.get("query_count")

#         if declared_count != len(queries):
#             raise ValueError(
#                 f"query_count says {declared_count}, "
#                 f"but found {len(queries)} queries"
#             )

#         query_ids = [query.get("query_id") for query in queries]

#         if len(query_ids) != len(set(query_ids)):
#             raise ValueError("Duplicate query_id values found")

#         for query in queries:
#             required_fields = {
#                 "query_id",
#                 "department",
#                 "query",
#                 "expected_answer",
#                 "relevant_chunks",
#                 "evaluation_role",
#             }

#             missing = required_fields - query.keys()

#             if missing:
#                 raise ValueError(
#                     f"{query.get('query_id')}: missing fields {missing}"
#                 )

#             if not query["query"].strip():
#                 raise ValueError(
#                     f"{query['query_id']}: empty query"
#                 )

#             if not query["expected_answer"].strip():
#                 raise ValueError(
#                     f"{query['query_id']}: empty expected answer"
#                 )

#             allowed_levels = self.access_resolver(
#                 query["evaluation_role"]
#             )

#             for chunk in query["relevant_chunks"]:
#                 access_level = chunk["access_level"]

#                 if (
#                     allowed_levels is not None
#                     and access_level not in allowed_levels
#                 ):
#                     raise ValueError(
#                         f"{query['query_id']}: gold chunk "
#                         f"{chunk['source']} is not accessible to role "
#                         f"{query['evaluation_role']}"
#                     )

#     @staticmethod
#     def _check_access(
#         results: list[dict],
#         allowed_levels: tuple[str, ...] | list[str] | None,
#         query_id: str,
#         method: str,
#     ) -> None:
#         """Fail immediately if retrieval returns an unauthorized chunk."""

#         if allowed_levels is None:
#             return

#         for result in results:
#             metadata = result.get("metadata") or {}
#             access_level = metadata.get("access_level")

#             if access_level not in allowed_levels:
#                 raise PermissionError(
#                     f"Permission leakage in {query_id} ({method}): "
#                     f"retrieved access_level={access_level!r}"
#                 )

#     def _evaluate_method(
#         self,
#         results: list[dict],
#         relevant: set[ChunkKey],
#         k_values: tuple[int, ...],
#     ) -> dict:
#         retrieved_keys = [
#             self._chunk_key(result.get("metadata") or {})
#             for result in results
#         ]

#         # Duplicate results should not artificially improve metrics.
#         if len(retrieved_keys) != len(set(retrieved_keys)):
#             raise ValueError("Duplicate chunks found in retrieval results")

#         metrics = {}

#         for k in k_values:
#             metrics.update(
#                 calculate_all_metrics(
#                     retrieved=retrieved_keys,
#                     relevant=relevant,
#                     k=k,
#                 )
#             )

#         retrieved_details = []

#         for result in results:
#             metadata = result.get("metadata") or {}

#             retrieved_details.append({
#                 "source": metadata.get("source"),
#                 "document_id": metadata.get("document_id"),
#                 "chunk_id": metadata.get("chunk_id"),
#                 "access_level": metadata.get("access_level"),
#             })

#         return {
#             "metrics": metrics,
#             "retrieved_chunks": retrieved_details,
#             "retrieved_count": len(results),
#         }

#     @staticmethod
#     def _aggregate(
#         records: list[dict],
#         group_field: str | None = None,
#     ) -> dict:
#         groups = defaultdict(list)

#         for record in records:
#             group = (
#                 record[group_field]
#                 if group_field
#                 else "overall"
#             )
#             groups[group].append(record)

#         output = {}

#         for group, group_records in groups.items():
#             output[group] = {}

#             for method in METHODS:
#                 output[group][method] = {}

#                 metric_names = group_records[0]["methods"][method][
#                     "metrics"
#                 ].keys()

#                 for metric_name in metric_names:
#                     values = [
#                         record["methods"][method]["metrics"][metric_name]
#                         for record in group_records
#                     ]

#                     output[group][method][metric_name] = (
#                         sum(values) / len(values)
#                     )

#         return output

#     def run(
#         self,
#         dataset: dict,
#         top_k: int = 10,
#     ) -> dict:
#         if top_k <= 0:
#             raise ValueError("top_k must be greater than zero")

#         if top_k > 20:
#             raise ValueError("top_k cannot exceed 20")

#         self._validate_dataset(dataset)

#         k_values = tuple(
#             k for k in K_VALUES if k <= top_k
#         )

#         if not k_values:
#             raise ValueError("No valid K values selected")

#         records = []

#         for query in dataset["queries"]:
#             query_id = query["query_id"]
#             role = query["evaluation_role"]

#             allowed_levels = self.access_resolver(role)

#             relevant = self._relevant_keys(query)

#             # One hybrid call gives us all three rankings.
#             # This avoids embedding the same question twice.
#             retrieval_output = self.retrieval_service.hybrid_search(
#                 question=query["query"],
#                 top_k=top_k,
#                 allowed_access_levels=allowed_levels,
#             )

#             method_results = {
#                 "vector": retrieval_output["vector_results"],
#                 "bm25": retrieval_output["bm25_results"],
#                 "hybrid": retrieval_output["fused_results"],
#             }

#             evaluated_methods = {}

#             for method, results in method_results.items():
#                 self._check_access(
#                     results=results,
#                     allowed_levels=allowed_levels,
#                     query_id=query_id,
#                     method=method,
#                 )

#                 evaluated_methods[method] = self._evaluate_method(
#                     results=results,
#                     relevant=relevant,
#                     k_values=k_values,
#                 )

#             records.append({
#                 "query_id": query_id,
#                 "department": query["department"],
#                 "evaluation_role": role,
#                 "query": query["query"],
#                 "expected_answer": query["expected_answer"],
#                 "relevant_chunks": query["relevant_chunks"],
#                 "methods": evaluated_methods,
#             })

#         return {
#             "dataset_name": dataset["dataset_name"],
#             "query_count": len(records),
#             "k_values": list(k_values),
#             "methods": list(METHODS),
#             "overall": self._aggregate(records),
#             "by_department": self._aggregate(
#                 records,
#                 group_field="department",
#             ),
#             "by_role": self._aggregate(
#                 records,
#                 group_field="evaluation_role",
#             ),
#             "query_results": records,
#         }

from collections import defaultdict
from collections.abc import Callable
from typing import Any, Protocol
import time

from evaluation.metrics import calculate_all_metrics


ChunkKey = tuple[str, str]

K_VALUES = (1, 3, 5, 10)

METHODS = (
    "vector",
    "bm25",
    "hybrid",
    "hybrid_reranked",
)


class RetrievalServiceProtocol(Protocol):
    def hybrid_search(
        self,
        question: str,
        top_k: int = 5,
        allowed_access_levels=None,
    ) -> dict:
        ...


class EvaluationRunner:
    """Evaluate retrieval methods against a gold-standard dataset."""

    def __init__(
        self,
        retrieval_service: RetrievalServiceProtocol,
        access_resolver: Callable[[str], Any],
    ) -> None:
        self.retrieval_service = retrieval_service
        self.access_resolver = access_resolver

    @staticmethod
    def _chunk_key(metadata: dict) -> ChunkKey:
        document_id = metadata.get("document_id")
        chunk_id = metadata.get("chunk_id")

        if document_id is None or chunk_id is None:
            raise ValueError(
                "Retrieved chunk is missing document_id or chunk_id"
            )

        return str(document_id), str(chunk_id)

    @classmethod
    def _relevant_keys(cls, query: dict) -> set[ChunkKey]:
        relevant = {
            (
                str(chunk["document_id"]),
                str(chunk["chunk_id"]),
            )
            for chunk in query["relevant_chunks"]
        }

        if not relevant:
            raise ValueError(
                f"Query {query['query_id']} has no relevant chunks"
            )

        return relevant

    def _validate_dataset(self, dataset: dict) -> None:
        queries = dataset.get("queries")

        if not isinstance(queries, list) or not queries:
            raise ValueError(
                "Dataset must contain a non-empty queries list"
            )

        if dataset.get("query_count") != len(queries):
            raise ValueError(
                "query_count does not match the actual query count"
            )

        query_ids = [query.get("query_id") for query in queries]

        if len(query_ids) != len(set(query_ids)):
            raise ValueError("Duplicate query_id values found")

        required_fields = {
            "query_id",
            "department",
            "query",
            "expected_answer",
            "relevant_chunks",
            "evaluation_role",
        }

        for query in queries:
            missing = required_fields - query.keys()

            if missing:
                raise ValueError(
                    f"{query.get('query_id')}: missing fields {missing}"
                )

            if not query["query"].strip():
                raise ValueError(
                    f"{query['query_id']}: empty query"
                )

            if not query["expected_answer"].strip():
                raise ValueError(
                    f"{query['query_id']}: empty expected answer"
                )

            allowed_levels = self.access_resolver(
                query["evaluation_role"]
            )

            for chunk in query["relevant_chunks"]:
                if (
                    allowed_levels is not None
                    and chunk["access_level"] not in allowed_levels
                ):
                    raise ValueError(
                        f"{query['query_id']}: gold chunk "
                        f"{chunk['source']} is inaccessible to "
                        f"{query['evaluation_role']}"
                    )

    @staticmethod
    def _check_access(
        results: list[dict],
        allowed_levels,
        query_id: str,
        method: str,
    ) -> None:

        if allowed_levels is None:
            return

        for result in results:
            metadata = result.get("metadata") or {}
            access_level = metadata.get("access_level")

            if access_level not in allowed_levels:
                raise PermissionError(
                    f"Permission leakage in {query_id} ({method}): "
                    f"access_level={access_level!r}"
                )

    def _evaluate_method(
        self,
        results: list[dict],
        relevant: set[ChunkKey],
        k_values: tuple[int, ...],
    ) -> dict:

        retrieved_keys = [
            self._chunk_key(result.get("metadata") or {})
            for result in results
        ]

        if len(retrieved_keys) != len(set(retrieved_keys)):
            raise ValueError("Duplicate chunks found in retrieval results")

        metrics = {}

        for k in k_values:
            metrics.update(
                calculate_all_metrics(
                    retrieved=retrieved_keys,
                    relevant=relevant,
                    k=k,
                )
            )

        retrieved_details = []

        for result in results:
            metadata = result.get("metadata") or {}

            retrieved_details.append({
                "source": metadata.get("source"),
                "document_id": metadata.get("document_id"),
                "chunk_id": metadata.get("chunk_id"),
                "access_level": metadata.get("access_level"),
            })

        return {
            "metrics": metrics,
            "retrieved_chunks": retrieved_details,
            "retrieved_count": len(results),
        }

    @staticmethod
    def _aggregate(
        records: list[dict],
        group_field: str | None = None,
    ) -> dict:

        groups = defaultdict(list)

        for record in records:
            group = (
                record[group_field]
                if group_field
                else "overall"
            )
            groups[group].append(record)

        output = {}

        for group, group_records in groups.items():
            output[group] = {}

            for method in METHODS:
                output[group][method] = {}

                metric_names = group_records[0]["methods"][method][
                    "metrics"
                ].keys()

                for metric_name in metric_names:
                    values = [
                        record["methods"][method]["metrics"][metric_name]
                        for record in group_records
                    ]

                    output[group][method][metric_name] = (
                        sum(values) / len(values)
                    )

        return output

    def run(
        self,
        dataset: dict,
        top_k: int = 10,
    ) -> dict:

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        if top_k > 20:
            raise ValueError("top_k cannot exceed 20")

        self._validate_dataset(dataset)

        k_values = tuple(
            k for k in K_VALUES if k <= top_k
        )

        if not k_values:
            raise ValueError("No valid K values selected")

        records = []
        end_to_end_latencies = []
        rerank_latencies = []

        for query in dataset["queries"]:
            query_id = query["query_id"]
            role = query["evaluation_role"]

            allowed_levels = self.access_resolver(role)
            relevant = self._relevant_keys(query)

            start_time = time.perf_counter()

            retrieval_output = self.retrieval_service.hybrid_search(
                question=query["query"],
                top_k=top_k,
                allowed_access_levels=allowed_levels,
            )

            end_to_end_latency = (
                time.perf_counter() - start_time
            ) * 1000

            rerank_latency = float(
                retrieval_output.get("rerank_latency_ms", 0.0)
            )

            end_to_end_latencies.append(end_to_end_latency)
            rerank_latencies.append(rerank_latency)

            method_results = {
                "vector": retrieval_output["vector_results"][:top_k],
                "bm25": retrieval_output["bm25_results"][:top_k],
                "hybrid": retrieval_output["candidate_results"][:top_k],
                "hybrid_reranked": retrieval_output["fused_results"][:top_k],
            }

            evaluated_methods = {}

            for method, results in method_results.items():
                self._check_access(
                    results=results,
                    allowed_levels=allowed_levels,
                    query_id=query_id,
                    method=method,
                )

                evaluated_methods[method] = self._evaluate_method(
                    results=results,
                    relevant=relevant,
                    k_values=k_values,
                )

            records.append({
                "query_id": query_id,
                "department": query["department"],
                "evaluation_role": role,
                "query": query["query"],
                "expected_answer": query["expected_answer"],
                "relevant_chunks": query["relevant_chunks"],
                "latency": {
                    "end_to_end_ms": round(end_to_end_latency, 3),
                    "rerank_ms": round(rerank_latency, 3),
                },
                "methods": evaluated_methods,
            })

        average_rerank_latency_ms = (
            sum(rerank_latencies) / len(rerank_latencies)
            if rerank_latencies
            else 0.0
        )

        return {
            "dataset_name": dataset["dataset_name"],
            "query_count": len(records),
            "k_values": list(k_values),
            "methods": list(METHODS),
            "reranking_enabled": True,
            "average_rerank_latency_ms": round(
                average_rerank_latency_ms, 3
            ),
            "latency_summary": {
                "average_end_to_end_ms": round(
                    sum(end_to_end_latencies) / len(end_to_end_latencies),
                    3,
                ),
                "average_rerank_ms": round(
                    sum(rerank_latencies) / len(rerank_latencies),
                    3,
                ),
                "average_rerank_latency_ms": round(
                    average_rerank_latency_ms, 3
                ),
                "total_rerank_ms": round(
                    sum(rerank_latencies), 3
                ),
            },
            "overall": self._aggregate(records),
            "by_department": self._aggregate(
                records,
                group_field="department",
            ),
            "by_role": self._aggregate(
                records,
                group_field="evaluation_role",
            ),
            "query_results": records,
        }
