import pytest

from app.services.claim_evaluation import evaluate_claim_cases


def test_claim_evaluation_aggregates_human_verdicts_and_citation_quality() -> None:
    report = evaluate_claim_cases(
        [
            {
                "query_id": "q1",
                "claims": [
                    {
                        "claim_id": "c1",
                        "verdict": "supported",
                        "cited_source_ids": ["S1", "S2"],
                        "relevant_source_ids": ["S1"],
                    },
                    {
                        "claim_id": "c2",
                        "verdict": "unsupported",
                        "cited_source_ids": [],
                        "relevant_source_ids": ["S3"],
                    },
                ],
            },
            {
                "query_id": "q2",
                "claims": [
                    {
                        "claim_id": "c1",
                        "verdict": "contradicted",
                        "cited_source_ids": ["S4"],
                        "relevant_source_ids": ["S5"],
                    }
                ],
            },
        ]
    )

    assert report["query_count"] == 2
    assert report["claim_count"] == 3
    assert report["averaging"] == "micro"
    metrics = report["metrics"]
    assert metrics["claim_support_rate"] == pytest.approx(1 / 3)
    assert metrics["claim_contradiction_rate"] == pytest.approx(1 / 3)
    assert metrics["claim_unsupported_rate"] == pytest.approx(1 / 3)
    assert metrics["claim_citation_coverage"] == pytest.approx(2 / 3)
    assert metrics["citation_precision"] == pytest.approx(1 / 3)
    assert metrics["citation_recall"] == pytest.approx(1 / 3)


def test_claim_evaluation_rejects_empty_dataset_and_claims() -> None:
    with pytest.raises(ValueError, match="At least one"):
        evaluate_claim_cases([])
    with pytest.raises(ValueError, match="object"):
        evaluate_claim_cases([None])
    with pytest.raises(ValueError, match="claims"):
        evaluate_claim_cases([{"query_id": "q1", "claims": []}])


@pytest.mark.parametrize(
    "claim",
    [
        {
            "claim_id": "",
            "verdict": "supported",
            "cited_source_ids": [],
            "relevant_source_ids": [],
        },
        {
            "claim_id": "c1",
            "verdict": "unknown",
            "cited_source_ids": [],
            "relevant_source_ids": [],
        },
        {
            "claim_id": "c1",
            "verdict": [],
            "cited_source_ids": [],
            "relevant_source_ids": [],
        },
        {
            "claim_id": "c1",
            "verdict": "supported",
            "cited_source_ids": ["S1", "S1"],
            "relevant_source_ids": [],
        },
        {
            "claim_id": "c1",
            "verdict": "supported",
            "cited_source_ids": [],
            "relevant_source_ids": [""],
        },
    ],
)
def test_claim_evaluation_rejects_invalid_claim_labels(claim) -> None:
    with pytest.raises(ValueError):
        evaluate_claim_cases([{"query_id": "q1", "claims": [claim]}])


def test_claim_evaluation_rejects_duplicate_query_and_claim_ids() -> None:
    case = {
        "query_id": "q1",
        "claims": [
            {
                "claim_id": "c1",
                "verdict": "supported",
                "cited_source_ids": ["S1"],
                "relevant_source_ids": ["S1"],
            },
            {
                "claim_id": "c1",
                "verdict": "supported",
                "cited_source_ids": ["S1"],
                "relevant_source_ids": ["S1"],
            },
        ],
    }
    with pytest.raises(ValueError, match="Duplicate claim_id"):
        evaluate_claim_cases([case])
    duplicate_query = {
        "query_id": "q1",
        "claims": [
            {
                "claim_id": "c2",
                "verdict": "supported",
                "cited_source_ids": ["S2"],
                "relevant_source_ids": ["S2"],
            }
        ],
    }
    valid_case = {
        "query_id": "q1",
        "claims": [
            {
                "claim_id": "c1",
                "verdict": "supported",
                "cited_source_ids": ["S1"],
                "relevant_source_ids": ["S1"],
            }
        ],
    }
    with pytest.raises(ValueError, match="Duplicate query_id"):
        evaluate_claim_cases([valid_case, duplicate_query])
