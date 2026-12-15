from collections.abc import Collection, Sequence


def citation_metrics(
    predicted_source_ids: Sequence[str],
    relevant_source_ids: Collection[str],
) -> dict[str, float]:
    """Measure citation-set precision, recall, and F1 against human labels.

    This measures source selection only. It does not establish that individual
    claims are entailed by the cited source content.
    """
    predicted = set(predicted_source_ids)
    relevant = set(relevant_source_ids)
    true_positives = len(predicted & relevant)
    precision = true_positives / len(predicted) if predicted else 0.0
    recall = true_positives / len(relevant) if relevant else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def evaluate_answer_cases(cases: Sequence[dict[str, object]]) -> dict[str, object]:
    """Macro-average citation quality and abstention accuracy over labeled answers."""
    if not cases:
        raise ValueError("At least one answer evaluation case is required")

    totals = {"citation_precision": 0.0, "citation_recall": 0.0, "citation_f1": 0.0}
    abstention_correct = 0

    for case in cases:
        predicted = case.get("predicted_citations")
        relevant = case.get("relevant_citations")
        predicted_abstained = case.get("predicted_abstained")
        expected_abstained = case.get("expected_abstained")

        if not isinstance(predicted, list) or not all(isinstance(item, str) for item in predicted):
            raise ValueError("predicted_citations must be a list of strings")
        if not isinstance(relevant, list) or not all(isinstance(item, str) for item in relevant):
            raise ValueError("relevant_citations must be a list of strings")
        if not isinstance(predicted_abstained, bool) or not isinstance(expected_abstained, bool):
            raise ValueError("predicted_abstained and expected_abstained must be booleans")

        metrics = citation_metrics(predicted, relevant)
        totals["citation_precision"] += metrics["precision"]
        totals["citation_recall"] += metrics["recall"]
        totals["citation_f1"] += metrics["f1"]
        abstention_correct += predicted_abstained == expected_abstained

    count = len(cases)
    return {
        "case_count": count,
        "averaging": "macro",
        "metrics": {
            name: round(value / count, 6) for name, value in totals.items()
        }
        | {"abstention_accuracy": round(abstention_correct / count, 6)},
    }
