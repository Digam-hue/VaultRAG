# VaultRAG Retrieval Evaluation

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
- Results should not be treated as production performance guarantees.
