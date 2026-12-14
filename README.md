# EnterpriseRAG

**An open-source, enterprise-oriented Retrieval-Augmented Generation platform for trustworthy answers over private organizational knowledge.**

EnterpriseRAG is being built as a standalone portfolio project demonstrating end-to-end Forward Deployed AI Engineering: understanding an operational problem, integrating heterogeneous enterprise documents, enforcing tenant and document permissions, retrieving evidence, producing traceable answers, and measuring system quality.

> **Project status:** Discovery and architecture phase. The repository is intentionally being built in verified increments; features are not considered implemented until code, tests, and documented evidence exist.

## Problem

Organizations store critical knowledge across contracts, policies, reports, manuals, and operational documents. Traditional keyword search misses semantic relationships, while generic chat interfaces often produce answers without sufficient evidence, current-version awareness, or access-control guarantees.

EnterpriseRAG aims to provide a controlled knowledge interface where users can ask natural-language questions and receive answers grounded in authorized source material.

## Product goals

- Ingest and process common business document formats.
- Preserve document structure, page references, and source metadata.
- Support semantic, lexical, and hybrid retrieval.
- Rerank candidate passages before answer generation.
- Return source-grounded answers with inspectable citations.
- Respect tenant, collection, and document-level access policies.
- Track document versions and keep indexes consistent with source state.
- Evaluate retrieval and answer quality using reproducible datasets.
- Run locally through containers with replaceable model and storage providers.

## Planned capabilities

| Area | Capability |
|---|---|
| Document intelligence | PDF, DOCX, TXT, Markdown and spreadsheet ingestion; extraction metadata; page/section provenance |
| Retrieval | Vector search, lexical search, hybrid fusion, metadata filtering |
| Ranking | Configurable reranking pipeline |
| Answering | Evidence-constrained generation, abstention, citation validation |
| Enterprise controls | Tenant isolation, RBAC, collection permissions, audit events |
| Lifecycle | Versioning, re-indexing, deletion propagation, idempotent ingestion |
| Evaluation | Retrieval metrics, citation checks, answer faithfulness review, regression datasets |
| Operations | Background processing, health checks, structured logs, metrics and tracing |

## Intended architecture

The system is organized around replaceable boundaries:

- **API and application layer** — authentication, tenant context, use cases, and API contracts.
- **Document pipeline** — parsing, normalization, chunking, metadata, and ingestion jobs.
- **Retrieval layer** — lexical, vector, hybrid fusion, and reranking.
- **Answering layer** — model adapters, evidence assembly, generation, and citation validation.
- **Persistence layer** — relational metadata, vector index, and object storage.
- **Governance layer** — authorization, auditability, lifecycle controls, and evaluation.

See [Architecture](docs/ARCHITECTURE.md), [Product Specification](docs/PRODUCT_SPEC.md), and [Roadmap](docs/ROADMAP.md).

## Development principles

1. Build this repository as an independently runnable product.
2. Keep provider-specific code behind explicit interfaces.
3. Treat authorization as part of retrieval, not as a UI concern.
4. Never silently fabricate citations or claim unsupported answers are grounded.
5. Make ingestion and deletion idempotent and observable.
6. Measure retrieval and answer quality instead of relying on subjective demos.
7. Document trade-offs and limitations in Architecture Decision Records (ADRs).
8. Keep demo data synthetic or explicitly licensed; never commit private company or customer data.

## Planned local development stack

Initial choices are documented as provisional in ADR-0001:

- Python and FastAPI for the backend.
- PostgreSQL with pgvector for metadata and vector retrieval.
- PostgreSQL full-text search for the first lexical retrieval implementation.
- Redis for caching and background-job coordination where required.
- S3-compatible object storage for original files and derived artifacts.
- A TypeScript web client for the user interface.
- Docker Compose for reproducible local infrastructure.
- Pytest for backend testing and Playwright for browser-level testing.

Model providers, parsers, embedding models, and rerankers will be accessed through replaceable adapters.

## Repository status

| Phase | Status |
|---|---|
| 00 — Product discovery and requirements | In progress |
| 01 — Architecture and technical decisions | In progress |
| 02 — Repository foundation | Not started |
| 03 — Document intelligence | Not started |
| 04 — Retrieval engine | Not started |
| 05 — Reranking and grounded generation | Not started |
| 06 — Enterprise security and governance | Not started |
| 07 — Frontend | Not started |
| 08 — Evaluation and testing | Not started |
| 09 — Production readiness and release | Not started |

## Non-goals for the initial release

- Training a foundation model from scratch.
- Replacing an organization's document management system.
- Executing actions in ERP/CRM systems.
- Treating model-generated answers as authoritative legal or compliance advice.
- Claiming production readiness before security, evaluation, and operational gates pass.

## License

MIT. See [LICENSE](LICENSE).
