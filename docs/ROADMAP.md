# EnterpriseRAG — Implementation Roadmap

Status is updated only when the phase exit criteria are met.

## Phase 00 — Product discovery and requirements
**Status: Complete**
- [x] Define product scope, users, journeys, functional and non-functional requirements.
- [x] Approve v0.1 scope and acceptance gates.

## Phase 01 — Architecture and technical decisions
**Status: Complete**
- [x] Define component boundaries, lifecycle, domain model, API contracts, tenancy, authorization, and threat model.
- [x] Approve architecture baseline.

## Phase 02 — Repository foundation
**Status: Complete — backend CI and clean-checkout full-stack startup verified**
- [x] Backend and frontend foundations.
- [x] Database migrations and Docker Compose.
- [x] CI formatting, lint, migration, test, coverage, and Compose checks.
- [x] Backend coverage gate (70% minimum; latest confirmed: 72.49%, 103 tests after grounded generation and citation validation).

## Phase 03 — Document intelligence
**Status: In progress — retention, orphan reconciliation, deletion crash recovery, concurrency, and RustFS S3 integration are implemented; production load testing remains**
- [x] Upload validation for PDF, DOCX, XLSX, TXT, and Markdown.
- [x] Canonical parsing, normalized representation, provenance, and chunking.
- [x] PostgreSQL-backed durable ingestion queue, retry, lease recovery, and heartbeat.
- [x] PostgreSQL integration tests for concurrent claims, lease renewal, retry persistence, and expired-lease recovery.
- [x] Storage adapter contract with local filesystem implementation.
- [x] S3-compatible object storage adapter (endpoint, bucket, region, and credentials configurable).
- [x] Durable deletion outbox; document deletion tombstones immediately, removes chunks/metadata transactionally, and asynchronously deletes source objects with retry.
- [x] PostgreSQL integration tests for deletion outbox execution, source-object removal, tombstone cleanup, and stale failure-handler protection.
- [x] PostgreSQL concurrency tests for parallel deletion workers, concurrent stale-ingestion failure vs. document deletion, expired deletion leases, and idempotent retry after object deletion.
- [x] Optional document retention (disabled unless explicitly configured), tombstoning, ingestion cancellation, and durable source deletion.
- [x] Local/S3 object listing and grace-period orphan detection with report-only default and opt-in outbox deletion.
- [x] PostgreSQL integration tests for retention and orphan deletion enqueueing.
- [x] S3-compatible storage integration test against RustFS in CI (put, head, download, paginated listing, delete).

## Phase 04 — Retrieval engine
**Status: Complete**
- [x] Provider-neutral embeddings, pgvector persistence, lexical retrieval, hybrid retrieval, RRF, and authenticated search.
- [x] Tenant/collection permission scoping, document/source/section/page filters, ready-document enforcement, and per-stage retrieval diagnostics.

## Phase 05 — Reranking and grounded generation
**Status: In progress — grounded generation, conversation persistence/history, and optional reranking implemented; evaluation remains**
- [x] Provider-neutral generation contract and OpenAI-compatible Chat Completions adapter.
- [x] Bounded evidence assembly with source identifiers and prompt-injection isolation for retrieved text.
- [x] Citation allow-list validation, inline citation validation, malformed-output handling, and abstention.
- [x] Authenticated answer API reusing tenant/collection authorization and retrieval diagnostics.
- [x] Tenant- and user-owned conversations with ordered message persistence, citations/diagnostics snapshots, and authenticated create/list/detail endpoints.
- [x] Answer requests can create a conversation automatically or append a turn to an owned conversation; user and assistant messages are persisted atomically.
- [x] Provider-neutral reranker contract, optional Cohere-compatible adapter/configuration, fallback to RRF, and ranking tests.
- [x] Docker Compose forwards optional reranker endpoint, model, key, and timeout settings to the API container.
- [x] Reranker factory configuration and malformed provider response regression tests.
- [x] Atomic answer-turn persistence with ownership checks, conversation context, and abstention history.

## Phase 06 — Enterprise security and governance
**Status: In progress**
- [x] Authentication, tenant isolation, and collection read/write grants.
- [x] Tenant member listing, role updates, and membership removal with owner-only privilege boundaries and last-owner protection.
- [x] Permission-checked source download endpoint with tenant and collection read-grant enforcement and temporary-file cleanup.
- [x] Tenant-scoped audit event storage, migration, admin-only paginated read API, and atomic audit recording for membership changes, document upload/deletion, and collection access grants/revocations.
- [x] Password change with authentication-version increment and access-token revocation.
- [x] Owner/admin enrollment of already-registered users into a tenant, with role boundaries and audit recording.
- [x] Secure text/Markdown preview with authorization checks, bounded size, UTF-8 validation, safe response headers, and temporary-file cleanup.
- [x] Fail-closed grounded-output schema and citation validation; retrieved evidence and conversation history are explicitly untrusted.
- [x] Add PostgreSQL integration tests for cross-tenant document IDs, collection read grants, preview, download, and temporary-file cleanup.
- [ ] Complete adversarial model evaluation and remaining account lifecycle operations (external email invitations, recovery, and MFA).

## Phase 07 — Frontend
**Status: In progress — authenticated API-connected workspace implemented; browser E2E and session hardening remain**
- [x] Registration/login, collection list/create, document upload/status, search, grounded answer, citation display, conversation history, member management, and audit event views.
- [x] Authenticated document preview/download actions and password-change UI.
- [x] Explicit CORS origin allowlist and internal API endpoint configuration for the same-origin BFF.
- [x] Add Playwright browser acceptance coverage for registration, document ingestion, lexical search, and cross-tenant collection isolation.
- [ ] Execute the browser suite in CI and resolve any environment or application failures.
- [x] Use a same-origin Next.js BFF with HttpOnly/SameSite session cookies, server-side JWT forwarding, session restoration, and Origin checks for mutations.
- [ ] Complete independent CSRF/session security testing, cookie/TLS deployment review, and rate limiting before production deployment.

## Phase 08 — Evaluation and testing
**Status: In progress — offline retrieval and answer metrics plus live benchmark tooling implemented; reviewed corpus and measured evaluation remain**
- [x] Offline Precision@K, Recall@K, MRR@K, and binary NDCG@K calculations with macro-averaged reporting.
- [x] JSON dataset contract, retrieval CLI runner, synthetic sample, and unit tests.
- [x] Citation precision/recall/F1 and abstention accuracy metrics, answer-evaluation CLI, synthetic contract sample, and unit tests.
- [x] Live PostgreSQL/pgvector benchmark runner for lexical, vector, hybrid RRF, and configured reranking, including ranking metrics and latency summaries.
- [x] Add PostgreSQL smoke coverage for the live benchmark's tenant/collection scope validation and lexical metrics path.
- [x] Human relevance-labeling protocol and fail-closed tenant/collection validation for benchmark collections and positive chunk labels.
- [ ] Build a representative, permission-cleared evaluation corpus with human relevance labels.
- [ ] Execute live evaluations against the reviewed corpus and compare retrieval strategies.
- [x] Add human-reviewed claim-level faithfulness labels, source-overlap metrics, validation, CLI, synthetic contract sample, and annotation protocol; execution against reviewed answers remains pending.
- [ ] Run citation and abstention evaluation against reviewed answers and review claim-level faithfulness results.
- [x] Add production configuration guardrails that reject the built-in development JWT secret and secrets shorter than 32 characters, with regression tests.
- [ ] Expand security regression suite and execute it against the supported database stack.
- [ ] Establish a reproducible load baseline.

## Phase 09 — Production readiness and release
**Status: In progress — container hardening, migration-aware readiness, environment template, and backup/restore scripts implemented; operational validation remains**
- [x] Run API and web runtime containers as non-root users.
- [x] Parameterize production secrets, database credentials, CORS origins, and frontend API base URL.
- [x] Readiness verifies that applied Alembic revisions match the application's migration heads.
- [x] Add restricted custom-format PostgreSQL backup and explicitly confirmed restore scripts.
- [x] Document production configuration, readiness checks, and recovery procedures in a runbook.
- [x] Add an evidence-based release checklist and unreleased changelog.
- [x] Add an automated PostgreSQL backup/restore smoke drill to the full-stack CI workflow.
- [ ] Confirm successful CI recovery drill and define object-storage backup, retention, and off-site recovery policy.
- [x] Add opt-in authenticated Prometheus API request counters and latency histograms with bounded route labels.
- [ ] Add worker metrics, distributed traces, alerting, ingress rate limits, and deployment-specific secret management.
- [x] Configure scheduled CodeQL analysis for Python/TypeScript and Dependabot updates for Python, npm, Docker, and GitHub Actions.
- [ ] Execute and review CodeQL/dependency/container/secret scan findings; complete threat-model review.
- [ ] Run clean production-like install, load tests, demo, and release checklist.

## Working rules
- Do not mark a feature complete because a folder, interface, or placeholder exists.
- Every phase requires test evidence and reviewable artifacts.
- Update this roadmap in the same change that completes the work.
- Do not introduce a cross-project shared core.
- Keep example data synthetic or appropriately licensed.
