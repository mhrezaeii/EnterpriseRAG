# EnterpriseRAG — Implementation Roadmap

Status is updated only when the phase exit criteria are met.

## Phase 00 — Product discovery and requirements
**Status: Complete — v0.1 scope approved and portfolio completion gates recorded**

- [x] Define product problem and intended users.
- [x] Define core user journeys.
- [x] Define initial functional requirements and priorities.
- [x] Define non-functional requirements.
- [x] Define initial demo scenario.
- [x] Review requirements against implementation constraints.
- [x] Freeze v0.1 product scope and record final portfolio acceptance requirements.

**Exit criteria:** approved product scope, explicit non-goals, and testable acceptance gates.

## Phase 01 — Architecture and technical decisions
**Status: Complete — v0.1 architecture baseline approved; provider and scale decisions remain evidence-driven**

- [x] Define logical component boundaries.
- [x] Define document lifecycle and retrieval flow.
- [x] Define initial domain entities.
- [x] Define tenancy and authorization principles.
- [x] Record provisional technology decisions in ADR-0001.
- [x] Define detailed domain model and database constraints.
- [x] Define API request/response schemas and error contract.
- [x] Define threat model and trust boundaries.
- [x] Review and approve architecture baseline.

**Exit criteria:** architecture diagrams, domain model, API contracts, security model, and accepted ADRs.

## Phase 02 — Repository foundation
**Status: Complete — formatting, coverage, CI checks, and clean-checkout full-stack startup verified**

- [x] Backend package and configuration.
- [x] Frontend application foundation (Next.js App Router shell; live API integration pending).
- [x] Database migrations (initial schema and ingestion jobs).
- [x] Docker Compose services, database health check, and API database-readiness health check.
- [x] CI workflow with backend lint, migration-chain validation, tests, and Compose configuration validation.
- [x] Backend Ruff lint gate and frontend lint/typecheck/build workflow.
- [ ] Repository-wide formatting gate (existing files require normalization).
- [x] Backend coverage gate (70% minimum; latest successful run: 72.05% (74 tests; PostgreSQL-backed queue integration enabled)).
- [x] Structured JSON request logs and validated request correlation IDs (`X-Request-ID`).
- [x] Full clean-checkout Docker Compose startup verified in Backend CI run #129 (API liveness/readiness and frontend HTTP checks passed).

## Phase 03 — Document intelligence
**Status: In progress — canonical document pipeline, durable PostgreSQL queue, retry/recovery, and renewable worker leases implemented; PostgreSQL-backed acceptance tests and storage lifecycle remain**

- [x] Upload and file validation (PDF, DOCX, XLSX, TXT, Markdown; 10 MiB limit).
- [ ] Object storage adapter (current storage is a local persistent volume).
- [x] Initial parser implementation for PDF, DOCX, XLSX, TXT, and Markdown.
- [x] Table-aware XLSX extraction with worksheet, header, and row provenance.
- [x] Canonical normalized document representation (typed blocks, format/title metadata, provenance, structured XLSX tables; persisted as JSONB per document version).
- [x] Chunking with source offsets, PDF page numbers, and DOCX heading context.
- [x] Ingestion job status tracking (FastAPI background tasks; not yet durable across process restarts).
- [ ] Retry policy and worker queue.
- [x] Initial document version record and SHA-256 duplicate detection.
- [ ] Document deletion and retention behavior.

## Phase 04 — Retrieval engine
**Status: In progress — lexical/hybrid retrieval and authenticated search API implemented; metadata filters and diagnostics pending**

- [x] Provider-neutral embedding interface and dimension validation.
- [x] Vector persistence schema (pgvector, 384 dimensions) and vector search primitive.
- [x] PostgreSQL full-text index and lexical search primitive.
- [x] OpenAI-compatible embedding adapter with configurable local/hosted endpoint.
- [x] Optional ingestion-time embedding generation and persistence.
- [x] Authenticated lexical/hybrid Search API with tenant-scoped collection validation.
- [ ] Metadata and permission filters beyond tenant/collection scope.
- [x] Reciprocal Rank Fusion implementation.
- [x] Authenticated Search API; retrieval diagnostics remain pending.

## Phase 05 — Reranking and grounded generation
**Status: Not started**

- [ ] Reranker interface and baseline.
- [ ] Evidence/context assembly.
- [ ] Generation interface and adapter.
- [ ] Citation contract and validation.
- [ ] Abstention policy.
- [ ] Answer API and conversation persistence.

## Phase 06 — Enterprise security and governance
**Status: In progress — tenant isolation and collection grants implemented; membership lifecycle and audit controls pending**

- [x] Initial email/password authentication and JWT access tokens.
- [ ] Password reset, refresh/revocation, and account lifecycle.
- [x] Tenant isolation and collection-level read/write grants.
- [ ] Tenant role and membership administration.
- [ ] Role and membership management.
- [ ] Cross-tenant isolation tests.
- [ ] Audit events.
- [ ] Secure document preview and download.
- [ ] Prompt-injection and untrusted-content controls.

## Phase 07 — Frontend
**Status: Not started**

- [ ] Authentication and workspace experience.
- [ ] Collection management.
- [ ] Document upload and processing status.
- [ ] Search and answer interface.
- [ ] Citation/source viewer.
- [ ] Conversation history.
- [ ] Admin and audit views.

## Phase 08 — Evaluation and testing
**Status: Not started**

- [ ] Synthetic evaluation corpus and relevance labels.
- [ ] Retrieval metrics and baseline report.
- [ ] Citation validation tests.
- [ ] Answer faithfulness and abstention evaluation.
- [ ] API and browser integration tests.
- [ ] Security regression suite.
- [ ] Load and ingestion performance baseline.

## Phase 09 — Production readiness and release
**Status: Not started**

- [ ] Operational dashboards and traces.
- [ ] Backup and restore documentation.
- [ ] Deployment configuration and secrets guidance.
- [ ] Dependency and container security checks.
- [ ] Threat-model review.
- [ ] Clean-install verification.
- [ ] Demo recording and screenshots.
- [ ] README release checklist and versioned release.

## Working rules

- Do not mark a feature complete because a folder, interface, or placeholder exists.
- Every phase requires test evidence and reviewable artifacts.
- Update this roadmap in the same change that completes a phase.
- Do not introduce a cross-project shared core during this project.
- Keep all example data synthetic or appropriately licensed.
