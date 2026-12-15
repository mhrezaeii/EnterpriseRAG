# Human relevance-labeling guide

This guide defines how to build a permission-cleared benchmark set for EnterpriseRAG. The benchmark must not be used to compare retrieval strategies until the labels have been reviewed.

## 1. Corpus eligibility

- Use a dedicated evaluation tenant and collections containing documents the evaluation team is authorized to process.
- Prefer synthetic, public-domain, or explicitly approved internal documents.
- Do not export customer content, personal data, credentials, or confidential text into benchmark JSON.
- Keep source documents and annotation notes in the approved storage location. The benchmark JSON should contain identifiers and labels, not copied document passages.

## 2. Query design

Create realistic questions that represent the target users' information needs:
- direct fact lookup;
- multi-section or multi-document questions;
- terminology and acronym variants;
- questions requiring date/version awareness;
- intentionally unanswerable questions.

Avoid queries that merely repeat a chunk verbatim. Include a stable, non-sensitive `query_id`.

## 3. Relevance definition

A chunk is relevant when it contains evidence that materially helps answer the query correctly, with enough context to avoid a misleading interpretation.

- **3 — Direct:** independently contains the answer or decisive supporting evidence.
- **2 — Supporting:** useful context or a necessary part of a multi-part answer, but not sufficient alone.
- **1 — Weak:** topically related but does not materially support a correct answer.
- **0 — Not relevant:** unrelated, contradictory without being the authoritative correction, or misleading.

The current benchmark runner uses binary relevance: labels 2 and 3 should be included in `relevant_chunk_ids`; labels 0 and 1 should not. Preserve graded judgments separately if a future graded metric is introduced.

## 4. Review process

1. Have two annotators independently judge each query against candidate chunks.
2. Resolve disagreements with a third reviewer or documented adjudication.
3. Record the final relevant chunk UUIDs from the approved evaluation tenant.
4. Include unanswerable questions with an empty `relevant_chunk_ids` list.
5. Re-run the benchmark after any corpus, chunking, embedding, or ranking change.

## 5. Dataset contract

Use the schema in `live-benchmark-README.md`. Each case requires:
- a stable `query_id`;
- the natural-language `query`;
- an authorized `tenant_id`;
- one or more authorized `collection_ids`;
- reviewed `relevant_chunk_ids`.

The benchmark runner verifies that each collection belongs to the specified tenant and each positive relevance label belongs to one of those collections, under that tenant, and references a ready document. A failed scope check aborts the run.

## 6. Reporting

Report:
- dataset version and corpus snapshot;
- number of answerable and unanswerable queries;
- annotator/reviewer process;
- Precision@K, Recall@K, MRR@K, and NDCG@K by retrieval strategy;
- mean, median, and P95 latency;
- provider/model identifiers and configuration;
- known limitations and any missing strategies.

Do not claim production superiority from synthetic examples or a small convenience sample. Keep the same query set, corpus snapshot, and configuration when comparing strategies.
