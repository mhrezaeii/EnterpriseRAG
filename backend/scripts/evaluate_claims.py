import argparse
import json
from pathlib import Path

from app.services.claim_evaluation import evaluate_claim_cases


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Aggregate human-reviewed claim-level faithfulness labels."
    )
    parser.add_argument(
        "dataset",
        type=Path,
        help="JSON file containing a top-level 'cases' array",
    )
    args = parser.parse_args()

    try:
        payload = json.loads(args.dataset.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        parser.error(f"Could not read valid JSON dataset: {exc}")
    if not isinstance(payload, dict) or not isinstance(payload.get("cases"), list):
        parser.error("Dataset must be a JSON object with a 'cases' array")
    try:
        report = evaluate_claim_cases(payload["cases"])
    except (ValueError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
