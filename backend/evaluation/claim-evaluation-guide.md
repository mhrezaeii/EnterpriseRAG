# Claim-level faithfulness review

This workflow adds human-reviewed claim-level evidence assessment to the answer evaluation utilities. It deliberately does not use an LLM-as-judge or claim to infer entailment automatically.

## Reviewer protocol

1. Split each generated answer into atomic factual claims. Exclude greetings, opinions, and purely stylistic statements.
2. For every claim, inspect the exact cited source passages in the approved application or document store.
3. Assign one verdict:
   - `supported`: cited evidence directly entails the claim in context.
   - `contradicted`: cited evidence conflicts with the claim.
   - `unsupported`: cited evidence does not establish the claim, or no citation is provided.
4. Record all source IDs that materially support the claim in `relevant_source_ids`; record the answer's actual citations in `cited_source_ids`.
5. Use two independent reviewers for high-impact datasets and adjudicate disagreements.
6. Do not copy source passages, private answer text, PII, credentials, or confidential content into the evaluation dataset. Use stable IDs and labels only; keep reviewer notes in approved storage.

## Dataset contract

A JSON object contains a non-empty `cases` array. Each case has a unique `query_id` and a non-empty `claims` array. Each claim has a unique `claim_id` within its query, a verdict, and two arrays of source IDs.

See `claim-evaluation-sample.json` for a synthetic example.

Run from the `backend` directory:

```bash
python scripts/evaluate_claims.py evaluation/claim-evaluation-sample.json
```

## Metrics

- Claim support rate: supported claims / all reviewed factual claims.
- Claim contradiction rate: contradicted claims / all reviewed factual claims.
- Claim unsupported rate: unsupported claims / all reviewed factual claims.
- Claim citation coverage: claims with at least one predicted citation / all reviewed factual claims.
- Citation precision and recall: micro-aggregated overlap between predicted and reviewer-identified relevant source IDs.

These are aggregates of human judgments. They are not an automatic faithfulness detector, and a high citation overlap score alone does not establish entailment. Always report the review protocol, corpus snapshot, sample size, and adjudication method.
