import argparse
import json
from pathlib import Path

from app.services.evaluation import evaluate_retrieval_cases


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate ranked retrieval results against labeled chunk IDs.")
    parser.add_argument("dataset", type=Path, help="JSON file containing a top-level 'cases' array")
    parser.add_argument("--ks", default="1,3,5,10", help="Comma-separated positive cutoffs (default: 1,3,5,10)")
    args = parser.parse_args()

    payload = json.loads(args.dataset.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("cases"), list):
        parser.error("Dataset must be a JSON object with a 'cases' array")
    try:
        ks = tuple(int(value) for value in args.ks.split(","))
        report = evaluate_retrieval_cases(payload["cases"], ks=ks)
    except (ValueError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
