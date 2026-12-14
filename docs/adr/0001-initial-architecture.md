# ADR-0001: Initial Architecture and Technology Baseline

- **Status:** Accepted provisionally
- **Date:** 2026-12-14
- **Decision owners:** Project maintainers
- **Scope:** First independently runnable EnterpriseRAG release

## Context

EnterpriseRAG must be demonstrable as a standalone public repository while retaining credible enterprise concerns: document provenance, hybrid retrieval, tenant isolation, replaceable AI providers, asynchronous ingestion, and reproducible evaluation.

The first version should avoid unnecessary distributed infrastructure and keep local setup practical.

## Decisions

### Backend and API
Use Python with FastAPI.

Rationale:
- Strong ecosystem for document processing and model integration.
- Typed request/response contracts and generated OpenAPI.
- Suitable for asynchronous I/O and independently testable application services.

### Primary persistence and retrieval
Use PostgreSQL with pgvector for relational metadata and vector storage. Use PostgreSQL full-text search for the first lexical retrieval baseline.

Rationale:
- Reduces operational complexity for the first deployment.
- Allows metadata, tenant filters, lexical search, and vector search to share a transactional boundary.
- Keeps a migration path open if measured scale later justifies a dedicated search engine.

### Background processing
Use a worker process and Redis-backed job coordination for ingestion.

Rationale:
- Parsing and embedding are long-running tasks and should not block API requests.
- Job state and retry behavior need explicit lifecycle handling.

The exact task framework will be selected during repository foundation after a small compatibility and operational review.

### Object storage
Use an S3-compatible object-storage interface, with MinIO as the local development implementation.

Rationale:
- Separates file bytes from relational metadata.
- Makes local development reproducible.
- Allows later deployment to a compatible object store without changing domain logic.

### Frontend
Use TypeScript and Next.js for the web application.

Rationale:
- Mature ecosystem for application-style dashboards.
- Type safety and maintainable component architecture.
- API remains independently usable without the web client.

### AI provider boundaries
Define application-owned interfaces for parsing, embeddings, reranking, and answer generation. Do not bind domain services directly to one model vendor.

Rationale:
- Provider choice may change based on quality, language coverage, cost, privacy, and local deployment constraints.
- Evaluation must compare providers through the same contracts.

### Deployment
Use Docker Compose for the first end-to-end environment.

Rationale:
- One-command local setup is valuable for public portfolio review.
- Production orchestration is premature before workload and reliability measurements exist.

### Testing
Use Pytest for backend unit/integration tests and Playwright for browser end-to-end tests.

## Consequences

Positive:
- A contributor can run the system locally without a paid hosted dependency.
- The first version uses a small number of operational components.
- Retrieval and provider layers can evolve independently.
- Tenant-aware filtering can be tested against a single persistence boundary.

Trade-offs:
- PostgreSQL may not be the optimal retrieval engine at very large scale.
- Redis introduces an additional service for background work.
- Parser and model quality depend on selected implementations and corpus characteristics.
- A modular monolith may need decomposition only when deployment or team constraints justify it.

## Deferred decisions

- Exact parser and OCR implementations.
- Exact embedding and reranking models.
- Exact LLM provider and local inference option.
- Task framework selection.
- Detailed tenant authorization strategy and whether to add PostgreSQL row-level security.
- Production deployment platform and scaling topology.
- Shared libraries or shared services across the six portfolio repositories.

## Revisit triggers

Revisit this ADR if:
- Evaluation shows PostgreSQL retrieval cannot meet the required quality or latency.
- Corpus size or concurrency measurements justify a dedicated search service.
- A provider adapter cannot meet privacy or language requirements.
- Operational evidence shows the selected queue or storage layer is unsuitable.
- Security review identifies a need for stronger database-enforced tenant isolation.
