# EnterpriseRAG

**An open-source, enterprise-oriented Retrieval-Augmented Generation platform for trustworthy answers over private organizational knowledge.**

EnterpriseRAG demonstrates end-to-end Forward Deployed AI Engineering: integrating organizational documents, enforcing tenant and document permissions, retrieving evidence, producing traceable answers, and measuring system quality.

> **Project status:** Active implementation; not yet production-ready. The backend includes tenant- and collection-scoped retrieval, durable ingestion/deletion, local and S3-compatible storage, validated grounded answers, optional reranking, conversation history, audit events, permission-checked preview/download, and password-change session revocation. The frontend now has an authenticated API-connected workspace. Reviewed-corpus evaluation, successful browser E2E execution, load testing, full operational validation, and production security review remain outstanding.

## Current implementation

- FastAPI application with versioned API routing and structured request logging.
- SQLAlchemy 2 async persistence, PostgreSQL, Alembic migrations, and pgvector.
- Tenant identity, Argon2 password hashing, signed JWT authentication, membership revalidation, and collection read/write grants.
- Tenant-scoped PDF, DOCX, XLSX, TXT, Markdown, and JSON upload with size/type validation and SHA-256 duplicate detection. JSON ingestion preserves nested object/array paths for retrieval.
- Provenance-aware extraction and chunking with document versions, page/section metadata, and 384-dimensional embeddings.
- Durable PostgreSQL ingestion queue with atomic job claiming, worker leases, retries, and crash recovery.
- Local filesystem and S3-compatible storage adapters.
- Durable storage-deletion outbox, tombstone deletion, retention policies, and grace-period orphan reconciliation.
- Lexical PostgreSQL full-text search, pgvector cosine search, and Reciprocal Rank Fusion.
- Authenticated `POST /api/v1/search` with tenant and collection permission enforcement, document/source/section/page filters, and per-stage retrieval diagnostics.
- Authenticated `POST /api/v1/answers` with provider-neutral generation, OpenAI-compatible Chat Completions adapter, bounded evidence assembly, citation allow-list validation, abstention, and atomic turn persistence.
- Optional provider-neutral reranking contract with a Cohere-compatible HTTP adapter and RRF fallback.
- Docker Compose development environment with PostgreSQL, API, ingestion worker, and web application.
- Conversation history with tenant/user ownership, ordered user/assistant messages, persisted citations and retrieval diagnostics, and authenticated create/list/detail endpoints.
- Next.js App Router workspace with in-memory authentication, organization registration/login, collection management, document upload/status, authenticated preview/download, search, grounded answers, citations, conversation history, member roles, audit events, and password change.
- GitHub Actions validation for Ruff, PostgreSQL integration, RustFS S3-compatible integration, migrations, Docker Compose, clean-checkout startup, and Playwright full-stack browser acceptance tests.

### Ingestion, retrieval, and answering limitations

- Scanned PDFs require OCR, which is not enabled.
- Embeddings are optional. Without an embedding provider, search runs in lexical mode.
- The pgvector schema is fixed at 384 dimensions; configured embedding models must return exactly 384 values.
- Optional reranking uses a Cohere-compatible `/rerank` adapter; without configuration or when the provider fails, Reciprocal Rank Fusion remains the fallback.
- Grounded answers require a configured generation provider. If evidence exists but no generation provider is configured, the answer endpoint returns `503`; if retrieval finds no evidence, it abstains without calling a model.
- Answer turns are stored as ordered user/assistant messages; the latest 10 prior messages are supplied as conversation context, and conversation access is revalidated by tenant and owner.
- Browser authentication uses a same-origin Next.js BFF with an HttpOnly, SameSite cookie; the JWT is not exposed to browser JavaScript. Independent CSRF/session security review, rate limiting, and operational hardening remain required.
- Backup and restore scripts are provided, but recovery drills and backup retention/off-site storage have not yet been validated.
- Production-scale load testing, reviewed-corpus evaluation, vulnerability scanning, and independent security review remain outstanding.

## Run locally
Requirements: Docker Compose v2 and Python 3.11+ for local test execution. The API exposes `/health/live` for process liveness and `/health/ready` for database-backed readiness. Every API response includes an `X-Request-ID`; backend request logs are emitted as structured JSON.

```bash
docker compose up --build
```

The web workspace is available at `http://localhost:3000`; the API is available at `http://localhost:8000`; OpenAPI docs at `http://localhost:8000/docs`. PostgreSQL uses the pgvector-enabled image. Copy `.env.example` to `.env` and replace every production placeholder before deployment. Browser origins are allowlisted through `CORS_ALLOWED_ORIGINS`. Production mode rejects the built-in development secret. API and web runtime containers run as non-root users.

To enable semantic/hybrid retrieval, configure `EMBEDDING_BASE_URL`, `EMBEDDING_MODEL`, and optionally `EMBEDDING_API_KEY` in the API environment. The base URL must be the API prefix ending before `/embeddings` (for example, an OpenAI-compatible service's `/v1` URL). The model must return 384-dimensional vectors. If omitted, lexical search remains available.

To enable grounded answers, configure `GENERATION_BASE_URL`, `GENERATION_MODEL`, and optionally `GENERATION_API_KEY`. The base URL is the API prefix ending before `/chat/completions`. Optional controls are `GENERATION_TIMEOUT_SECONDS` (default 60) and `GENERATION_MAX_OUTPUT_TOKENS` (default 1200). The generation provider is not called when retrieval returns no evidence. Conversation turns (including abstentions) are persisted atomically; generation failures do not create partial turns.

To enable reranking, configure `RERANKER_BASE_URL`, `RERANKER_MODEL`, and optionally `RERANKER_API_KEY`. The adapter calls a Cohere-compatible `/rerank` endpoint. If unset or unavailable, hybrid search returns the RRF ranking.

Storage defaults to local filesystem. To use an S3-compatible service, set `STORAGE_BACKEND=s3`, `STORAGE_S3_BUCKET`, and the corresponding endpoint/region/access/secret settings. Retention remains disabled unless `DOCUMENT_RETENTION_DAYS` is explicitly set; orphan deletion is report-only unless `STORAGE_ORPHAN_CLEANUP_ENABLED=true`.

Register an organization with `POST /api/v1/auth/register` using `email`, `password`, `display_name`, and `organization_name`. The backend generates and stores the internal tenant ID and opaque tenant slug; neither identifier is required from, nor returned to, the client. Authenticate with `POST /api/v1/auth/login` using only `email` and `password`. The backend resolves the account's default workspace from its earliest membership and embeds that tenant context in the access token. Send the returned access token as `Authorization: Bearer <token>` to protected endpoints. Change a password through `POST /api/v1/auth/change-password`; this increments the user's authentication version and revokes existing access tokens, requiring a fresh login.

- `POST /api/v1/search`: retrieve authorized chunks. Optional `filters` support `document_ids`, `source_filenames`, `sections`, `page_from`, and `page_to`.
- `POST /api/v1/answers`: use the same request shape to generate an evidence-grounded answer. Optionally pass `conversation_id` to continue a conversation; omit it to create one automatically. The response includes the resulting ID, `abstained`, validated `citations`, and retrieval diagnostics.
- `POST /api/v1/conversations`: create an empty conversation (optional `title`).
- `GET /api/v1/conversations`: list the authenticated user's conversations in the active tenant.
- `GET /api/v1/conversations/{conversation_id}`: read a conversation and its ordered messages, citations, and diagnostics. Other users' and tenants' conversations are concealed with `404`.
- `GET /api/v1/members` and `GET /api/v1/audit-events`: inspect tenant membership and admin audit events, subject to role authorization.
- `GET /api/v1/documents/{document_id}/preview` and `/download`: read source content only after current tenant and collection permission checks. Inline preview supports text, Markdown, and JSON as safely sandboxed plain text.

Set a strong, unique `SECRET_KEY` and strong database credentials outside local development; rotate them securely and never commit production secrets. Use `bash scripts/backup-postgres.sh` for a restricted custom-format backup. Restore is destructive and requires `RESTORE_CONFIRM=YES bash scripts/restore-postgres.sh <backup-file>`; perform a recovery drill before relying on it.

Run backend tests:
```bash
cd backend
python -m pip install -e ".[dev]"
pytest --cov=app --cov-report=term-missing
```

## Product problem
Organizations store critical knowledge across contracts, policies, reports, manuals, and operational documents. Traditional keyword search misses semantic relationships, while generic chat interfaces often produce answers without sufficient evidence, current-version awareness, or access-control guarantees.

EnterpriseRAG aims to provide a controlled knowledge interface where users can ask natural-language questions and receive answers grounded in authorized source material.

## Planned capabilities
| Area | Capability |
|---|---|
| Document intelligence | PDF, DOCX, XLSX, TXT, Markdown, JSON and spreadsheet ingestion; JSON path metadata; page/section provenance |
| Retrieval | Vector search, lexical search, hybrid fusion, tenant-scoped collection filtering |
| Ranking | Configurable reranking pipeline |
| Answering | Evidence-constrained generation, abstention, citation validation |
| Enterprise controls | Tenant isolation, RBAC, collection permissions, audit events |
| Lifecycle | Versioning, re-indexing, deletion propagation, idempotent ingestion |
| Evaluation | Retrieval metrics, citation checks, answer faithfulness review, regression datasets |

## Architecture
The system is organized around replaceable API/application, document pipeline, retrieval, answering, persistence, and governance boundaries. See [Architecture](docs/ARCHITECTURE.md), [Product Specification](docs/PRODUCT_SPEC.md), [Roadmap](docs/ROADMAP.md), the [Production Deployment and Recovery Runbook](docs/PRODUCTION_RUNBOOK.md), the [Release Checklist](docs/RELEASE_CHECKLIST.md), and the [Nine-Phase Execution Record](docs/NINE_PHASE_EXECUTION.md).

## Development principles
1. Keep provider-specific code behind explicit interfaces.
2. Treat authorization as part of retrieval, not as a UI concern.
3. Never fabricate citations or claim unsupported answers are grounded.
4. Make ingestion and deletion idempotent and observable.
5. Measure retrieval and answer quality instead of relying on subjective demos.
6. Document trade-offs in Architecture Decision Records.
7. Keep demo data synthetic or explicitly licensed.

## Technology baseline
- Python, FastAPI, SQLAlchemy, Alembic.
- PostgreSQL with pgvector and full-text search.
- Docker Compose for reproducible local infrastructure.
- Pytest for backend testing and Playwright for full-stack browser acceptance tests.
- Provider-neutral parser, embedding, reranking, and generation adapters.

## Roadmap
| Phase | Status |
|---|---|
| 00 — Product discovery and requirements | Complete |
| 01 — Architecture and technical decisions | Complete |
| 02 — Repository foundation | Complete |
| 03 — Document intelligence | In progress — production load testing remains |
| 04 — Retrieval engine | Complete |
| 05 — Reranking and grounded generation | Implemented; reviewed evaluation pending |
| 06 — Enterprise security and governance | In progress — password/session lifecycle and secure preview/download implemented; full adversarial regression pending |
| 07 — Frontend | In progress — authenticated API-connected workspace; E2E testing pending |
| 08 — Evaluation and testing | In progress — harnesses implemented; reviewed corpus and measured results pending |
| 09 — Production readiness and release | In progress — non-root containers, migration-aware readiness, environment template and backup/restore scripts; operational validation pending |

## Non-goals for the initial release
- Training a foundation model from scratch.
- Replacing an organization's document management system.
- Executing actions in ERP/CRM systems.
- Treating model-generated answers as authoritative legal or compliance advice.
- Claiming production readiness before security, evaluation, and operational gates pass.

## License
MIT. See [LICENSE](LICENSE).