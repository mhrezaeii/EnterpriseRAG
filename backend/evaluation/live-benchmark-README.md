# Live retrieval benchmark

This runner executes the configured retrieval components against the current PostgreSQL/pgvector database and compares ranked chunk IDs with human relevance labels.

## Dataset

Provide a JSON object with a top-level `cases` array. Every case requires:
- `query_id`: non-sensitive stable label.
- `query`: the evaluation query.
- `tenant_id`: UUID of the authorized evaluation tenant.
- `collection_ids`: one or more collection UUIDs within that tenant.
- `relevant_chunk_ids`: human-reviewed relevant chunk UUID strings.

Example shape (replace every UUID with IDs from a permission-cleared test corpus):

```json
{
  "cases": [
    {
      "query_id": "policy-001",
      "query": "Who can approve access exceptions?",
      "tenant_id": "00000000-0000-0000-0000-000000000001",
      "collection_ids": ["00000000-0000-0000-0000-000000000002"],
      "relevant_chunk_ids": ["00000000-0000-0000-0000-000000000003"]
    }
  ]
}
```

## Run

From the `backend` directory, with database and provider environment variables configured:

```bash
python scripts/benchmark_retrieval.py evaluation/live-dataset.json --limit 10
```

The report compares lexical, vector, hybrid RRF, and (when configured) reranked retrieval (hybrid candidates when embeddings are configured, lexical candidates otherwise) using Precision@K, Recall@K, MRR@K, NDCG@K, plus mean/median/p95 latency (vector excludes embedding generation; hybrid includes the full embedding/retrieval/fusion path, and reranked includes reranking). Vector-based strategies are omitted when no embedding provider is configured. The benchmark uses the actual configured embedding and reranking services; it may incur provider cost.

## Safety and interpretation

Use only a permission-cleared evaluation database and human-reviewed labels. The runner scopes each query to the supplied tenant and collection IDs, but it is an operator tool and does not replace API authentication or authorization. Do not put document text, PII, secrets, or production customer data in the dataset.

Vector latency excludes embedding generation. Hybrid latency includes embedding generation, lexical/vector retrieval, and fusion; reranked latency includes its base retrieval path plus reranking. The synthetic examples elsewhere in this directory are contract demonstrations only and must not be used to claim production quality. A representative corpus is still required before comparing or selecting strategies.
