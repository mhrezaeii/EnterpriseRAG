# Answer evaluation dataset

Use this dataset to evaluate citation source selection and abstention decisions against human-reviewed labels.

## Dataset format

A JSON object with a top-level `cases` array. Each case must include:
- `query_id`: stable, non-sensitive identifier.
- `predicted_citations`: source IDs emitted by the answer system.
- `relevant_citations`: source IDs judged by reviewers as relevant to the answer.
- `predicted_abstained`: whether the system abstained.
- `expected_abstained`: whether reviewers judged the available evidence insufficient.

Run the evaluator from the `backend` directory:

```bash
python scripts/evaluate_answers.py evaluation/answers-sample.json
```

The report macro-averages citation precision, recall, F1, and abstention accuracy.

## Interpretation and limitations

Citation-set metrics assess whether the answer selected relevant sources. They do not prove that each factual claim is entailed by its cited source. Faithfulness still requires claim-level human review or a separately validated entailment evaluation. The human-review protocol and aggregation CLI are documented in `claim-evaluation-guide.md` and `scripts/evaluate_claims.py`. Empty predicted/relevant citation sets score zero for citation precision, recall, and F1; abstention is evaluated independently.

Only use permission-cleared data. Store identifiers and labels, not document contents, personal data, or production secrets.
