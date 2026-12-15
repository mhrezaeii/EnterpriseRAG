import pytest

from app.services.evaluation import evaluate_retrieval_cases, retrieval_metrics


def test_retrieval_metrics_calculate_precision_recall_mrr_and_ndcg() -> None:
    metrics = retrieval_metrics(["a", "b", "c"], {"b", "c"}, k=3)
    assert metrics["precision"] == pytest.approx(2 / 3)
    assert metrics["recall"] == 1.0
    assert metrics["mrr"] == 0.5
    assert metrics["ndcg"] == pytest.approx((1 / 2 + 1 / 1.5849625007) / (1 + 1 / 1.5849625007))


def test_retrieval_metrics_ignore_duplicate_results() -> None:
    metrics = retrieval_metrics(["a", "a", "b"], {"b"}, k=2)
    assert metrics["precision"] == 0.5
    assert metrics["recall"] == 1.0
    assert metrics["mrr"] == 0.5


def test_retrieval_metrics_return_zero_for_empty_relevance() -> None:
    assert retrieval_metrics(["a", "b"], set(), k=5) == {
        "precision": 0.0,
        "recall": 0.0,
        "mrr": 0.0,
        "ndcg": 0.0,
    }


def test_retrieval_metrics_validate_k() -> None:
    with pytest.raises(ValueError, match="k must be positive"):
        retrieval_metrics(["a"], {"a"}, k=0)


def test_dataset_evaluation_returns_macro_averages() -> None:
    result = evaluate_retrieval_cases(
        [
            {"retrieved_chunk_ids": ["a", "b"], "relevant_chunk_ids": ["a"]},
            {"retrieved_chunk_ids": ["x", "b"], "relevant_chunk_ids": ["b"]},
        ],
        ks=(1, 2),
    )
    assert result["query_count"] == 2
    assert result["averaging"] == "macro"
    assert result["metrics"]["@1"]["recall"] == 0.5
    assert result["metrics"]["@2"]["recall"] == 1.0


def test_dataset_evaluation_rejects_malformed_cases() -> None:
    with pytest.raises(ValueError, match="retrieved_chunk_ids"):
        evaluate_retrieval_cases([{"retrieved_chunk_ids": "not-a-list", "relevant_chunk_ids": []}])


def test_dataset_evaluation_requires_cases_and_positive_ks() -> None:
    with pytest.raises(ValueError, match="At least one"):
        evaluate_retrieval_cases([])
    with pytest.raises(ValueError, match="positive"):
        evaluate_retrieval_cases([{"retrieved_chunk_ids": [], "relevant_chunk_ids": []}], ks=(0,))
