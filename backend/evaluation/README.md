# Retrieval evaluation

This directory contains the input contract for the offline retrieval-metrics runner.

## Dataset format

Use a JSON object with a `cases` array. Each case represents one query and must contain:
- `query_id`: stable, non-sensitive identifier for the query (for dataset traceability).
- `retrieved_chunk_ids`: chunk IDs ordered from highest to lowest rank.
- `relevant_chunk_ids`: manually judged relevant chunk IDs for that query.

Only include data the organization is authorized to use. Do not put employee/customer PII, confidential document text, access tokens, or production secrets in evaluation files. The evaluator needs chunk IDs and relevance labels, not document contents.

## Run

From the `backend` directory:

```bash
python scripts/evaluate_retrieval.py evaluation/sample.json --ks 1,3,5,10
```

The report contains macro-averaged Precision@K, Recall@K, MRR@K, and binary NDCG@K. Precision uses K as its denominator even when fewer than K results are returned. Duplicate retrieved chunk IDs are ignored after their first occurrence.

## Important limitation

This runner scores a supplied ranking; it does not call the live retrieval API, create relevance judgments, or prove answer faithfulness. A real benchmark requires a reviewed, representative, permission-cleared query set with human-labeled relevant chunk IDs. Keep this synthetic sample out of production-quality claims.
