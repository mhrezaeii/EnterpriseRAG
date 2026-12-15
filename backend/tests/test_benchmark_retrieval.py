import pytest

from scripts.benchmark_retrieval import latency_summary, percentile, validate_dataset


def test_latency_summary_reports_mean_median_and_nearest_rank_p95() -> None:
    assert latency_summary([1.0, 2.0, 3.0, 4.0, 100.0]) == {
        "mean_ms": 22.0,
        "median_ms": 3.0,
        "p95_ms": 100.0,
    }


def test_latency_summary_handles_empty_values() -> None:
    assert latency_summary([]) == {"mean_ms": 0.0, "median_ms": 0.0, "p95_ms": 0.0}
    assert percentile([], 0.95) == 0.0


def test_validate_dataset_checks_tenant_and_collection_scope() -> None:
    case = {
        "query_id": "case-1",
        "query": "security policy",
        "tenant_id": "00000000-0000-0000-0000-000000000001",
        "collection_ids": ["00000000-0000-0000-0000-000000000002"],
        "relevant_chunk_ids": ["00000000-0000-0000-0000-000000000003"],
    }
    assert validate_dataset({"cases": [case]}) == [case]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"cases": []},
        {"cases": [{"query": "question", "tenant_id": "invalid", "collection_ids": ["bad"], "relevant_chunk_ids": []}]},
        {
            "cases": [
                {
                    "query": "question",
                    "tenant_id": "00000000-0000-0000-0000-000000000001",
                    "collection_ids": ["00000000-0000-0000-0000-000000000002"],
                    "relevant_chunk_ids": ["not-a-uuid"],
                }
            ]
        },
        {
            "cases": [
                {
                    "query": "",
                    "tenant_id": "00000000-0000-0000-0000-000000000001",
                    "collection_ids": ["00000000-0000-0000-0000-000000000002"],
                    "relevant_chunk_ids": [],
                }
            ]
        },
    ],
)
def test_validate_dataset_rejects_invalid_cases(payload) -> None:
    with pytest.raises(ValueError):
        validate_dataset(payload)
