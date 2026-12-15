from collections.abc import Collection, Sequence
import math


def retrieval_metrics(
    ranked_chunk_ids: Sequence[str],
    relevant_chunk_ids: Collection[str],
    *,
    k: int,
) -> dict[str, float]:
    """Calculate standard binary-relevance metrics for one ranked query.

    Duplicate retrieved IDs are ignored after their first occurrence. Precision@k
    uses k as its denominator, including when fewer than k results are returned.
    """
    if k <= 0:
        raise ValueError("k must be positive")

    relevant = set(relevant_chunk_ids)
    ranked: list[str] = []
    seen: set[str] = set()
    for chunk_id in ranked_chunk_ids:
        if chunk_id not in seen:
            ranked.append(chunk_id)
            seen.add(chunk_id)

    top_k = ranked[:k]
    hits = [1 if chunk_id in relevant else 0 for chunk_id in top_k]
    hit_count = sum(hits)
    precision = hit_count / k
    recall = hit_count / len(relevant) if relevant else 0.0

    reciprocal_rank = next(
        (1.0 / rank for rank, is_relevant in enumerate(hits, start=1) if is_relevant),
        0.0,
    )
    dcg = sum(
        gain / math.log2(rank + 1)
        for rank, gain in enumerate(hits, start=1)
    )
    ideal_hits = min(len(relevant), k)
    ideal_dcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    ndcg = dcg / ideal_dcg if ideal_dcg else 0.0

    return {
        "precision": precision,
        "recall": recall,
        "mrr": reciprocal_rank,
        "ndcg": ndcg,
    }


def evaluate_retrieval_cases(
    cases: Sequence[dict[str, object]],
    *,
    ks: Sequence[int] = (1, 3, 5, 10),
) -> dict[str, object]:
    """Return macro-averaged retrieval metrics for a labeled evaluation set."""
    if not cases:
        raise ValueError("At least one evaluation case is required")
    if not ks or any(k <= 0 for k in ks):
        raise ValueError("ks must contain positive integers")

    totals = {k: {"precision": 0.0, "recall": 0.0, "mrr": 0.0, "ndcg": 0.0} for k in ks}
    for case in cases:
        retrieved = case.get("retrieved_chunk_ids")
        relevant = case.get("relevant_chunk_ids")
        if not isinstance(retrieved, list) or not all(isinstance(item, str) for item in retrieved):
            raise ValueError("retrieved_chunk_ids must be a list of strings")
        if not isinstance(relevant, list) or not all(isinstance(item, str) for item in relevant):
            raise ValueError("relevant_chunk_ids must be a list of strings")
        for k in ks:
            metrics = retrieval_metrics(retrieved, relevant, k=k)
            for name, value in metrics.items():
                totals[k][name] += value

    query_count = len(cases)
    return {
        "query_count": query_count,
        "averaging": "macro",
        "metrics": {
            f"@{k}": {name: round(value / query_count, 6) for name, value in values.items()}
            for k, values in totals.items()
        },
    }
