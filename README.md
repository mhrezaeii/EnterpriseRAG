# EnterpriseRAG

**An open-source, enterprise-oriented Retrieval-Augmented Generation platform for trustworthy answers over private organizational knowledge.**

EnterpriseRAG demonstrates end-to-end Forward Deployed AI Engineering: integrating organizational documents, enforcing tenant and document permissions, retrieving evidence, producing traceable answers, and measuring system quality.

> **Project status:** Early implementation. The backend foundation, initial persistence models, tenant-scoped collection API, migration, and local container topology are in place. Authentication, document ingestion, retrieval, and answer generation are not implemented yet.

## Current implementation
- FastAPI application and versioned API router.
- SQLAlchemy 2 async persistence layer.
- Initial PostgreSQL schema for tenants, users, memberships, collections, documents, and document versions.
- Alembic migration `0001_initial`.
- Email/password registration and login with Argon2 password hashing and signed JWT access tokens.\n- Tenant membership is revalidated on authenticated requests.\n- Tenant-scoped collection create/list endpoints.\n- Tenant-scoped PDF, DOCX, TXT, and Markdown upload with size/type checks and SHA-256 duplicate detection.\n- Local persistent file storage, document versions, and ingestion job status.\n- Background text extraction for PDF, DOCX, TXT, and Markdown.
- Docker Compose development environment.
- Pytest checks for health, request validation, and identity-context validation.
- GitHub Actions backend test workflow.

## Run locally
Requirements: Docker Compose and Python 3.11+ for local test execution.

```bash
docker compose up --build
```

The API is available at `http://localhost:8000`; OpenAPI docs at `http://localhost:8000/docs`.

Register an organization with `POST /api/v1/auth/register`, then authenticate with `POST /api/v1/auth/login` using the returned `tenant_id`. Send the returned access token as `Authorization: Bearer <token>` to protected endpoints. Set a strong, unique `SECRET_KEY` outside local development; rotate it securely and never commit production secrets.

Run backend tests:
```bash
cd backend
python -m pip install -e ".[dev]"
pytest -q
```

## Product problem
Organizations store critical knowledge across contracts, policies, reports, manuals, and operational documents. Traditional keyword search misses semantic relationships, while generic chat interfaces often produce answers without sufficient evidence, current-version awareness, or access-control guarantees.

EnterpriseRAG aims to provide a controlled knowledge interface where users can ask natural-language questions and receive answers grounded in authorized source material.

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
- PostgreSQL; pgvector will be introduced with retrieval.
- Docker Compose for reproducible local infrastructure.
- Pytest for backend testing; Playwright is planned for browser tests.
- Provider-neutral parser, embedding, reranking, and generation adapters.

## Roadmap
| Phase | Status |
|---|---|
| 00 — Product discovery and requirements | In progress |
| 01 — Architecture and technical decisions | In progress |
| 02 — Repository foundation | In progress |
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