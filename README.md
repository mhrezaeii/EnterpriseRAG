# EnterpriseRAG

**An open-source, enterprise-oriented Retrieval-Augmented Generation platform for trustworthy answers over private organizational knowledge.**

EnterpriseRAG demonstrates end-to-end Forward Deployed AI Engineering: integrating organizational documents, enforcing tenant and document permissions, retrieving evidence, producing traceable answers, and measuring system quality.

> **Project status:** Early implementation. The repository now includes a responsive Next.js workspace shell, tenant-scoped ingestion, provenance-aware chunking, pgvector and PostgreSQL full-text retrieval, configurable embeddings, lexical/hybrid search, organization role gates, and collection-level read/write grants. The frontend is a non-functional foundation preview; API integration, durable queues, OCR, reranking, grounded answer generation, membership lifecycle, audit controls, and production security hardening remain outstanding.

## Current implementation
- FastAPI application and versioned API router.
- SQLAlchemy 2 async persistence layer.
- Initial PostgreSQL schema for tenants, users, memberships, collections, documents, document versions, and ingestion jobs.
- Alembic migrations for identity, ingestion jobs, pgvector-backed chunks, and collection grants.
- Email/password registration and login with Argon2 password hashing and signed JWT access tokens.
- Tenant membership is revalidated on authenticated requests.
- Tenant-scoped collection APIs with owner/admin creation and collection-level member grants.
- Collection read/write authorization applied to document upload, document listing, ingestion-job visibility, and search.
- Tenant-scoped PDF, DOCX, TXT, and Markdown upload with size/type checks and SHA-256 duplicate detection.
- Local persistent file storage, document versions, and ingestion job status.
- Background text extraction for PDF, DOCX, TXT, and Markdown, preserving page/section provenance.
- Configurable chunking and optional embedding generation during ingestion.
- pgvector cosine search, PostgreSQL full-text search, and Reciprocal Rank Fusion.
- Authenticated `POST /api/v1/search` with tenant and collection permission enforcement.
- OpenAI-compatible embedding adapter usable with local or hosted inference endpoints.
- Docker Compose development environment with PostgreSQL, API, and web application.
- Next.js App Router frontend foundation with responsive workspace dashboard shell (live API integration pending).
- Pytest checks for health, request validation, identity context, embedding batches, retrieval fusion, and organization role gates.
- GitHub Actions backend test workflow.

### Ingestion and retrieval limitations

- Files are stored on a local Docker volume; an S3-compatible storage adapter is not implemented.
- Processing currently uses FastAPI background tasks, not a durable queue. A process restart can interrupt an in-flight job.
- Scanned PDFs require OCR, which is not enabled.
- Embeddings are optional. Without provider configuration, ingestion still stores chunks and search runs in lexical mode.
- The pgvector schema is fixed at 384 dimensions; the configured embedding model must return exactly 384 values.
- Search returns retrieved chunks only. Reranking, grounded answer generation, citations, and abstention are not implemented.

## Run locally
Requirements: Docker Compose v2 and Python 3.11+ for local test execution. The API exposes `/health/live` for process liveness and `/health/ready` for database-backed readiness. Every API response includes an `X-Request-ID`; a safe caller-provided value is preserved, otherwise a UUID is generated. Backend request logs are emitted as structured JSON.

```bash
docker compose up --build
```

The web workspace is available at `http://localhost:3000`; the API is available at `http://localhost:8000`; OpenAPI docs at `http://localhost:8000/docs`. PostgreSQL uses the pgvector-enabled image. To enable semantic/hybrid retrieval, configure `EMBEDDING_BASE_URL`, `EMBEDDING_MODEL`, and optionally `EMBEDDING_API_KEY` in the API environment. The base URL must be the API prefix ending before `/embeddings` (for example, a local OpenAI-compatible service's `/v1` URL). The model must return 384-dimensional vectors. If these settings are omitted, lexical search remains available.

Register an organization with `POST /api/v1/auth/register`, then authenticate with `POST /api/v1/auth/login` using the returned `tenant_id`. Send the returned access token as `Authorization: Bearer <token>` to protected endpoints. Set a strong, unique `SECRET_KEY` outside local development; rotate it securely and never commit production secrets.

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
| Document intelligence | PDF, DOCX, TXT, Markdown and spreadsheet ingestion; extraction metadata; page/section provenance |
| Retrieval | Vector search, lexical search, hybrid fusion, tenant-scoped collection filtering |
| Ranking | Configurable reranking pipeline |
| Answering | Evidence-constrained generation, abstention, citation validation |
| Enterprise controls | Tenant isolation, RBAC, collection permissions, audit events |
| Lifecycle | Versioning, re-indexing, deletion propagation, idempotent ingestion |
| Evaluation | Retrieval metrics, citation checks, answer faithfulness review, regression datasets |

## Architecture
The system is organized around replaceable API/application, document pipeline, retrieval, answering, persistence, and governance boundaries. See [Architecture](docs/ARCHITECTURE.md), [Product Specification](docs/PRODUCT_SPEC.md), and [Roadmap](docs/ROADMAP.md).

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
- Pytest for backend testing; Playwright is planned for browser tests.
- Provider-neutral parser, embedding, reranking, and generation adapters.

## Roadmap
| Phase | Status |
|---|---|
| 00 — Product discovery and requirements | Complete |
| 01 — Architecture and technical decisions | Complete |
| 02 — Repository foundation | In progress |
| 03 — Document intelligence | In progress |
| 04 — Retrieval engine | In progress |
| 05 — Reranking and grounded generation | Not started |
| 06 — Enterprise security and governance | In progress — initial tenant/collection authorization implemented; membership lifecycle and audit controls pending |
| 07 — Frontend | Foundation started (Phase 02 web shell only) |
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