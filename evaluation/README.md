<!-- # VaultRAG Retrieval Evaluation

This module evaluates retrieval quality against a manually validated gold-standard dataset.

## Retrieval methods

- **Vector:** Semantic similarity search.
- **BM25:** Keyword-based retrieval.
- **Hybrid:** Reciprocal Rank Fusion (RRF) of vector and BM25 rankings.

## Metrics

- **Recall@K:** Fraction of relevant gold chunks retrieved.
- **Precision@K:** Fraction of top-K positions containing relevant chunks.
- **Hit Rate@K:** Whether at least one relevant chunk was retrieved.
- **MRR@K:** Reciprocal rank of the first relevant chunk.

## Dataset

The gold evaluation dataset is stored in:

`evaluation/datasets/vaultrag_gold_eval.json`

It contains manually validated queries, expected answers, relevant chunk references and evaluation roles.

## Embedding providers

### Local evaluation

Uses `sentence-transformers/all-MiniLM-L6-v2`.

- Re-embeds the exported document chunks in memory.
- Uses the same model for document and query embeddings.
- Does not modify the Chroma database.
- Requires the optional `sentence-transformers` dependency.

Install:

```bash
pip install -r requirements-evaluation-local.txt
```

### Voyage evaluation

Uses the configured Voyage embedding model and the existing Chroma collection.

- Does not re-index documents.
- Query embeddings must match the model used to index the Chroma collection.

## Running evaluation

From the project root:

```bash
python -m evaluation.run_evaluation --top-k 10 --embedding-provider local
```

For Voyage:

```bash
python -m evaluation.run_evaluation --top-k 10 --embedding-provider voyage
```

Run metric tests:

```bash
pytest tests/test_evaluation_metrics.py -v
```

## Output

Reports are generated under:

`evaluation/reports/`

Each run produces:

- Timestamped JSON results containing per-query details.
- Timestamped Markdown summary.

## Security

- Permissions are applied before ranking results.
- Unauthorized retrieved chunks cause evaluation to fail.
- Evaluation metrics measure retrieval quality, not answer-generation quality.

## Limitations

- The current gold dataset contains 30 queries.
- The evaluation corpus contains 20 synthetic TXT documents.
- Results should not be treated as production performance guarantees. -->


# VaultRAG Retrieval Evaluation

Evaluation uses local models and does not consume Voyage API requests.

## Models

- Embeddings: sentence-transformers/all-MiniLM-L6-v2
- Reranker: cross-encoder/ms-marco-MiniLM-L-6-v2
- Device: CPU

## Retrieval pipeline

1. Local document embeddings.
2. Vector similarity retrieval.
3. BM25 keyword retrieval.
4. Reciprocal Rank Fusion.
5. Local cross-encoder reranking.

## Comparison methods

- Vector
- BM25
- Hybrid (RRF before reranking)
- Hybrid + Reranking

Both hybrid methods use the same RRF candidate pool.

## Metrics

- Recall@K
- Precision@K
- Hit Rate@K
- MRR@K
- End-to-end latency
- Reranking latency
- Permission leakage checks

## Install evaluation dependencies

```bash
pip install -r requirements-evaluation-local.txt
```

## Run evaluation

```bash
python -m evaluation.run_evaluation \
    --top-k 10 \
    --candidate-k 20
```

## Run tests

```bash
pytest tests/test_local_reranker.py -v
pytest tests/test_evaluation_metrics.py -v
pytest tests/test_evaluator.py -v
pytest -q
```

## Output

Generated JSON and Markdown reports are saved under:

`evaluation/reports/`

## Security

- ACL filtering is applied before vector and keyword ranking.
- Permission leakage causes evaluation to fail.
- Reranking only reorders authorized candidates.

## Limitations

- 30 gold evaluation queries.
- 20 synthetic TXT documents.
- Local CPU model performance may differ from hosted reranking providers.
- Retrieval metrics do not evaluate generated answer quality.
