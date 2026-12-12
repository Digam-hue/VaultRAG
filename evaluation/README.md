
# VaultRAG Retrieval Evaluation

This module evaluates retrieval quality against a manually validated gold-standard dataset.

## Retrieval methods

- Vector: semantic similarity search.
- BM25: keyword-based retrieval.
- Hybrid: Reciprocal Rank Fusion of vector and BM25 rankings.

## Metrics

- Recall@K: fraction of gold chunks retrieved.
- Precision@K: fraction of top-K positions containing gold chunks.
- Hit Rate@K: whether at least one gold chunk was retrieved.
- MRR@K: reciprocal rank of the first relevant chunk.

## Dataset

The evaluation dataset is stored in:

`datasets/vaultrag_gold_eval.json`

Each query includes relevant chunk references and an evaluation role.

## Run

From the project root, with the virtual environment activated:

```bash
python -m pytest tests/test_evaluation_metrics.py -q
```

Then run the complete evaluation:

```bash
python -m evaluation.run_evaluation --top-k 10
```

Results are saved under `reports/` as timestamped JSON and Markdown files.

## Important

- The evaluation uses the existing Chroma collection.
- The evaluation uses the existing Voyage embedding provider.
- No documents are re-indexed or modified.
- Access permissions are applied using the existing role policy.
- The evaluator stops if it detects unauthorized retrieval.
- Evaluation metrics measure retrieval quality, not answer-generation quality.
