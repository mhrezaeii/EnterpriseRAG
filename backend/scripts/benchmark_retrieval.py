import argparse
import asyncio
import json
import math
import statistics
import time
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import SessionFactory
from app.models.knowledge import Chunk, Collection, Document
from app.services.embedding_factory import get_embedding_provider
from app.services.evaluation import evaluate_retrieval_cases
from app.services.reranker_factory import get_reranker
from app.services.retrieval import (
    RetrievedChunk,
    lexical_search,
    reciprocal_rank_fusion,
    rerank_chunks,
    vector_search,
)


def percentile(values: list[float], percentile_value: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, math.ceil(percentile_value * len(ordered)) - 1)
    return round(ordered[index], 3)


def latency_summary(values: list[float]) -> dict[str, float]:
    if not values:
        return {"mean_ms": 0.0, "median_ms": 0.0, "p95_ms": 0.0}
    return {
        "mean_ms": round(statistics.fmean(values), 3),
        "median_ms": round(statistics.median(values), 3),
        "p95_ms": percentile(values, 0.95),
    }


def validate_dataset(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or not isinstance(payload.get("cases"), list):
        raise ValueError("Dataset must be a JSON object with a 'cases' array")
    if not payload["cases"]:
        raise ValueError("Dataset must contain at least one case")

    for index, case in enumerate(payload["cases"]):
        if not isinstance(case, dict):
            raise ValueError(f"cases[{index}] must be an object")
        if not isinstance(case.get("query_id"), str) or not case["query_id"].strip():
            raise ValueError(f"cases[{index}].query_id must be a non-empty string")
        if not isinstance(case.get("query"), str) or not case["query"].strip():
            raise ValueError(f"cases[{index}].query must be a non-empty string")
        if not isinstance(case.get("tenant_id"), str):
            raise ValueError(f"cases[{index}].tenant_id must be a UUID string")
        if not isinstance(case.get("collection_ids"), list) or not case["collection_ids"]:
            raise ValueError(f"cases[{index}].collection_ids must be a non-empty list")
        if not all(isinstance(value, str) for value in case["collection_ids"]):
            raise ValueError(f"cases[{index}].collection_ids must contain UUID strings")
        if not isinstance(case.get("relevant_chunk_ids"), list) or not all(
            isinstance(value, str) for value in case["relevant_chunk_ids"]
        ):
            raise ValueError(f"cases[{index}].relevant_chunk_ids must be a list of chunk ID strings")
        uuid.UUID(case["tenant_id"])
        for collection_id in case["collection_ids"]:
            uuid.UUID(collection_id)
        for chunk_id in case["relevant_chunk_ids"]:
            uuid.UUID(chunk_id)
    return payload["cases"]


async def validate_case_scope(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    collection_ids: list[uuid.UUID],
    relevant_chunk_ids: list[str],
) -> None:
    scoped_collections = set(
        (
            await session.scalars(
                select(Collection.id).where(
                    Collection.tenant_id == tenant_id,
                    Collection.id.in_(collection_ids),
                )
            )
        ).all()
    )
    if scoped_collections != set(collection_ids):
        raise ValueError("A benchmark collection does not belong to the supplied tenant")

    if not relevant_chunk_ids:
        return

    expected_chunk_ids = {uuid.UUID(value) for value in relevant_chunk_ids}
    scoped_chunks = set(
        (
            await session.scalars(
                select(Chunk.id)
                .join(
                    Document,
                    (Document.id == Chunk.document_id)
                    & (Document.tenant_id == Chunk.tenant_id),
                )
                .where(
                    Chunk.tenant_id == tenant_id,
                    Chunk.collection_id.in_(collection_ids),
                    Chunk.id.in_(expected_chunk_ids),
                    Document.status == "ready",
                )
            )
        ).all()
    )
    if scoped_chunks != expected_chunk_ids:
        raise ValueError("A relevant chunk does not belong to the supplied tenant/collections or is not ready")


async def run_benchmark(cases: list[dict[str, Any]], limit: int) -> dict[str, Any]:
    embedding_provider = get_embedding_provider()
    reranker = get_reranker()
    strategies: dict[str, list[dict[str, Any]]] = {
        "lexical": [],
        "vector": [],
        "hybrid_rrf": [],
    }
    reranked_strategy = "hybrid_reranked" if embedding_provider is not None else "lexical_reranked"
    if reranker is not None:
        strategies[reranked_strategy] = []
    latencies: dict[str, list[float]] = {name: [] for name in strategies}
    case_results: list[dict[str, Any]] = []

    candidate_limit = limit * 3

    async with SessionFactory() as session:
        for case in cases:
            strategy_started = time.perf_counter()
            tenant_id = uuid.UUID(case["tenant_id"])
            collection_ids = [uuid.UUID(value) for value in case["collection_ids"]]
            query = case["query"]
            relevant = case["relevant_chunk_ids"]
            await validate_case_scope(
                session,
                tenant_id=tenant_id,
                collection_ids=collection_ids,
                relevant_chunk_ids=relevant,
            )
            row: dict[str, Any] = {"query_id": case.get("query_id"), "strategies": {}}

            strategy_started = time.perf_counter()
            started = time.perf_counter()
            lexical = await lexical_search(
                session,
                tenant_id=tenant_id,
                collection_ids=collection_ids,
                query=query,
                limit=candidate_limit,
            )
            elapsed = (time.perf_counter() - started) * 1000
            strategies["lexical"].append(
                {"retrieved_chunk_ids": [str(item.chunk_id) for item in lexical[:limit]], "relevant_chunk_ids": relevant}
            )
            latencies["lexical"].append(elapsed)
            row["strategies"]["lexical"] = {"returned": min(len(lexical), limit), "latency_ms": round(elapsed, 3)}

            vector: list[RetrievedChunk] = []
            fused: list[RetrievedChunk] = []
            if embedding_provider is not None:
                embedding = await embedding_provider.embed_query(query)
                vector_started = time.perf_counter()
                vector = await vector_search(
                    session,
                    tenant_id=tenant_id,
                    collection_ids=collection_ids,
                    query_vector=embedding.vector,
                    limit=candidate_limit,
                )
                vector_elapsed = (time.perf_counter() - vector_started) * 1000
                strategies["vector"].append(
                    {"retrieved_chunk_ids": [str(item.chunk_id) for item in vector[:limit]], "relevant_chunk_ids": relevant}
                )
                latencies["vector"].append(vector_elapsed)
                row["strategies"]["vector"] = {
                    "returned": min(len(vector), limit),
                    "latency_ms": round(vector_elapsed, 3),
                }

                fused = reciprocal_rank_fusion(vector, lexical, limit=candidate_limit)
                fused_elapsed = (time.perf_counter() - strategy_started) * 1000
                strategies["hybrid_rrf"].append(
                    {"retrieved_chunk_ids": [str(item.chunk_id) for item in fused[:limit]], "relevant_chunk_ids": relevant}
                )
                latencies["hybrid_rrf"].append(fused_elapsed)
                row["strategies"]["hybrid_rrf"] = {
                    "returned": min(len(fused), limit),
                    "latency_ms": round(fused_elapsed, 3),
                }

            if reranker is not None:
                rerank_candidates = fused if embedding_provider is not None else lexical
                if rerank_candidates:
                    ranked = await reranker.rerank(
                        query=query,
                        documents=[item.content for item in rerank_candidates],
                        top_n=limit,
                    )
                    reranked = (
                        rerank_chunks(rerank_candidates, [item.index for item in ranked], limit)
                        if ranked
                        else rerank_candidates[:limit]
                    )
                else:
                    reranked = []
                rerank_elapsed = (time.perf_counter() - strategy_started) * 1000
                strategies[reranked_strategy].append(
                    {
                        "retrieved_chunk_ids": [str(item.chunk_id) for item in reranked],
                        "relevant_chunk_ids": relevant,
                    }
                )
                latencies[reranked_strategy].append(rerank_elapsed)
                row["strategies"][reranked_strategy] = {
                    "returned": len(reranked),
                    "latency_ms": round(rerank_elapsed, 3),
                }
            case_results.append(row)

    reports = {
        name: {
            **evaluate_retrieval_cases(rows, ks=(1, 3, 5, 10)),
            "latency": latency_summary(latencies[name]),
        }
        for name, rows in strategies.items()
        if rows
    }
    return {
        "query_count": len(cases),
        "limit": limit,
        "embedding_configured": embedding_provider is not None,
        "reranker_configured": reranker is not None,
        "strategies": reports,
        "cases": case_results,
        "limitations": [
            "Vector and hybrid strategies are omitted without an embedding provider; reranked strategy uses hybrid candidates when embeddings are configured and lexical candidates otherwise.",
            "Vector latency excludes embedding generation; hybrid and reranked latency includes embedding, lexical/vector retrieval, fusion, and reranking as applicable.",
            "Run against a permission-cleared, representative corpus; synthetic labels are not production evidence.",
            "Results are scoped by the tenant and collection IDs supplied in each case.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Benchmark live EnterpriseRAG retrieval strategies against human-labeled chunk IDs."
    )
    parser.add_argument("dataset", type=Path, help="JSON dataset with live query and scope information")
    parser.add_argument("--limit", type=int, default=10, help="Maximum chunks retrieved per strategy")
    args = parser.parse_args()
    if args.limit < 1 or args.limit > 100:
        parser.error("--limit must be between 1 and 100")

    try:
        payload = json.loads(args.dataset.read_text(encoding="utf-8"))
        cases = validate_dataset(payload)
        report = asyncio.run(run_benchmark(cases, args.limit))
    except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
