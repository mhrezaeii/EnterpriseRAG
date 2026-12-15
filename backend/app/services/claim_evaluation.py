from collections.abc import Sequence
from typing import Any

VALID_VERDICTS = {"supported", "contradicted", "unsupported"}


def evaluate_claim_cases(cases: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate human-reviewed claim-level faithfulness labels.

    This is a deterministic aggregation utility, not an automated entailment judge.
    Each claim must be labeled by a reviewer using the cited source content.
    """
    if not cases:
        raise ValueError("At least one claim evaluation case is required")

    total_claims = 0
    supported = 0
    contradicted = 0
    unsupported = 0
    claims_with_citations = 0
    citation_true_positives = 0
    citation_predictions = 0
    relevant_citations = 0

    seen_case_ids: set[str] = set()
    for case_index, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ValueError(f"cases[{case_index}] must be an object")
        query_id = case.get("query_id")
        claims = case.get("claims")
        if not isinstance(query_id, str) or not query_id.strip():
            raise ValueError(f"cases[{case_index}].query_id must be a non-empty string")
        if query_id in seen_case_ids:
            raise ValueError(f"Duplicate query_id: {query_id}")
        seen_case_ids.add(query_id)
        if not isinstance(claims, list) or not claims:
            raise ValueError(f"cases[{case_index}].claims must be a non-empty list")

        seen_claim_ids: set[str] = set()
        for claim_index, claim in enumerate(claims):
            if not isinstance(claim, dict):
                raise ValueError(f"cases[{case_index}].claims[{claim_index}] must be an object")
            claim_id = claim.get("claim_id")
            verdict = claim.get("verdict")
            predicted = claim.get("cited_source_ids")
            relevant = claim.get("relevant_source_ids")
            if not isinstance(claim_id, str) or not claim_id.strip():
                raise ValueError("claim_id must be a non-empty string")
            if claim_id in seen_claim_ids:
                raise ValueError(f"Duplicate claim_id in query {query_id}: {claim_id}")
            seen_claim_ids.add(claim_id)
            if not isinstance(verdict, str) or verdict not in VALID_VERDICTS:
                raise ValueError(f"verdict must be one of {sorted(VALID_VERDICTS)}")
            for field_name, value in (
                ("cited_source_ids", predicted),
                ("relevant_source_ids", relevant),
            ):
                if not isinstance(value, list) or not all(
                    isinstance(item, str) and item for item in value
                ):
                    raise ValueError(f"{field_name} must be a list of non-empty strings")
                if len(value) != len(set(value)):
                    raise ValueError(f"{field_name} must not contain duplicates")

            predicted_set = set(predicted)
            relevant_set = set(relevant)
            total_claims += 1
            supported += verdict == "supported"
            contradicted += verdict == "contradicted"
            unsupported += verdict == "unsupported"
            claims_with_citations += bool(predicted_set)
            citation_predictions += len(predicted_set)
            relevant_citations += len(relevant_set)
            citation_true_positives += len(predicted_set & relevant_set)

    precision = citation_true_positives / citation_predictions if citation_predictions else 0.0
    recall = citation_true_positives / relevant_citations if relevant_citations else 0.0
    return {
        "query_count": len(cases),
        "claim_count": total_claims,
        "averaging": "micro",
        "metrics": {
            "claim_support_rate": round(supported / total_claims, 6),
            "claim_contradiction_rate": round(contradicted / total_claims, 6),
            "claim_unsupported_rate": round(unsupported / total_claims, 6),
            "claim_citation_coverage": round(claims_with_citations / total_claims, 6),
            "citation_precision": round(precision, 6),
            "citation_recall": round(recall, 6),
        },
        "interpretation": (
            "Metrics aggregate human-assigned verdicts and source labels; "
            "they do not automatically determine whether claims are entailed."
        ),
    }
