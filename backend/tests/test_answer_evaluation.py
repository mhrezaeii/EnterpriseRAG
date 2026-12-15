import pytest

from app.services.answer_evaluation import citation_metrics, evaluate_answer_cases


def test_citation_metrics_calculate_precision_recall_and_f1() -> None:
    metrics = citation_metrics(["S1", "S2", "S99"], {"S1", "S2", "S3"})
    assert metrics["precision"] == pytest.approx(2 / 3)
    assert metrics["recall"] == pytest.approx(2 / 3)
    assert metrics["f1"] == pytest.approx(2 / 3)


def test_citation_metrics_handle_empty_sets() -> None:
    assert citation_metrics([], set()) == {"precision": 0.0, "recall": 0.0, "f1": 0.0}
    assert citation_metrics(["S1"], set()) == {"precision": 0.0, "recall": 0.0, "f1": 0.0}
    assert citation_metrics([], {"S1"}) == {"precision": 0.0, "recall": 0.0, "f1": 0.0}


def test_answer_evaluation_macro_averages_and_scores_abstention() -> None:
    report = evaluate_answer_cases(
        [
            {
                "predicted_citations": ["S1", "S99"],
                "relevant_citations": ["S1"],
                "predicted_abstained": False,
                "expected_abstained": False,
            },
            {
                "predicted_citations": [],
                "relevant_citations": [],
                "predicted_abstained": True,
                "expected_abstained": True,
            },
        ]
    )
    assert report["case_count"] == 2
    assert report["averaging"] == "macro"
    assert report["metrics"]["citation_precision"] == 0.25
    assert report["metrics"]["citation_recall"] == 0.5
    assert report["metrics"]["citation_f1"] == pytest.approx(1 / 3)
    assert report["metrics"]["abstention_accuracy"] == 1.0


def test_answer_evaluation_rejects_empty_or_malformed_cases() -> None:
    with pytest.raises(ValueError, match="At least one"):
        evaluate_answer_cases([])
    with pytest.raises(ValueError, match="predicted_citations"):
        evaluate_answer_cases(
            [
                {
                    "predicted_citations": "S1",
                    "relevant_citations": [],
                    "predicted_abstained": False,
                    "expected_abstained": False,
                }
            ]
        )
