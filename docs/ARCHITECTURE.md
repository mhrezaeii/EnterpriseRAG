# EnterpriseRAG — Architecture

**Status:** Approved v0.1 architecture baseline  
**Version:** 0.1

## 1. Architectural goals

1. Return answers grounded in authorized organizational evidence.
2. Preserve provenance from original file to extracted text, chunk, retrieval result, and citation.
3. Enforce tenant and collection boundaries throughout ingestion and query execution.
4. Make parsing, embeddings, reranking, and LLM providers replaceable.
5. Keep ingestion asynchronous and recoverable.
6. Make quality measurable through deterministic retrieval and evaluation interfaces.
7. Keep the product independently runnable for local demos.

## 2. Logical components

```text
                  Web Client
                      |
                      v
              FastAPI Application
                      |
          +-----------+-----------+
          |           |           |
       Identity    Use Cases    Admin/API
          |           |
          |     +-----+-------------------------+
          |     |               |               |
          v     v               v               v
      Tenant   Ingestion      Query          Document
      Context  Service        Service        Lifecycle
                  |              |
                  v              v
             Job Queue      Retrieval Pipeline
                  |              |
                  v       +------+-------+
             Parser       |              |
             Adapter   Lexical Search  Vector Search
                  |       |              |
             Normalize    +------+-------+
                  |              |
               Chunking       Fusion
                  |              |
             Embedding        Reranking
               Adapter           |
                  |              v
                  v         Evidence Set
              Persistence        |
                                  v
                           Answer Generator
                                  |
                           Citation Validator
                                  |
                                  v
                              Response

       PostgreSQL + pgvector | Redis | S3-compatible storage
```

## 3. Component responsibilities

### API and application layer
- Authenticate requests and establish trusted tenant/user context.
- Validate request contracts and enforce use-case authorization.
- Coordinate ingestion, search, answer, and document lifecycle operations.
- Return stable API response models and correlation identifiers.

### Document intelligence pipeline
- Validate file type, size, and upload ownership.
- Store original bytes before asynchronous processing.
- Extract structured text, tables, page/section references, and parser metadata.
- Normalize text without losing source offsets or structural boundaries.
- Create chunks with deterministic provenance.
- Generate embeddings via a provider-neutral interface.
- Publish a document as searchable only after all required stages succeed.

### Retrieval pipeline
- Apply tenant and collection filters before evidence leaves the persistence boundary.
- Run lexical and vector retrieval independently.
- Fuse candidate rankings using a configurable strategy (initial baseline: Reciprocal Rank Fusion).
- Optionally rerank the fused candidate set.
- Return typed evidence objects with immutable source references.

### Answering pipeline
- Build a bounded context from authorized evidence.
- Require the model to answer only from supplied evidence.
- Validate citation identifiers against the evidence set.
- Return an explicit insufficient-evidence state when support is missing.
- Keep provider-specific request/response formats behind adapters.

### Governance and operations
- Enforce role and collection permissions server-side.
- Record security-relevant actions in an audit trail.
- Propagate document replacement and deletion to all searchable representations.
- Emit structured logs, metrics, and traces for API and background work.

## 4. Initial deployment topology

Local development uses Docker Compose:

- `api`: FastAPI application.
- `worker`: asynchronous ingestion worker.
- `postgres`: relational metadata, lexical search, and pgvector.
- `redis`: queue coordination and optional cache.
- `object-storage`: S3-compatible file and artifact storage.
- `web`: TypeScript web application (introduced in the frontend phase).

The first implementation should minimize mandatory infrastructure. Redis and object storage are isolated behind interfaces so local tests can substitute in-memory or filesystem implementations where appropriate. Provider/model selection and production scaling remain evidence-driven implementation decisions; they do not change the approved logical boundaries.

## 5. Data ownership and tenancy

Every tenant-owned entity must carry a tenant identifier, including collections, documents, versions, chunks, jobs, conversations, and audit events.

Security rules:
- Tenant identity is derived from verified authentication context, never trusted from an arbitrary request body.
- Collection access is checked for every read, search, mutation, and citation resolution.
- Retrieval queries always include tenant and authorized collection filters.
- Chunk identifiers are not treated as authorization tokens.
- Background jobs carry an immutable tenant context and re-check document/collection state before publishing results.
- Tests must attempt cross-tenant access through direct IDs, search filters, job IDs, and citation endpoints.

PostgreSQL row-level security may be added as defense in depth after the application-level access model is tested. It is not a substitute for explicit authorization tests.

## 6. Document lifecycle

Initial state machine:

```text
UPLOADED -> QUEUED -> PROCESSING -> READY
                         |            |
                         v            v
                       FAILED      SUPERSEDED
                                      |
                                      v
                                   DELETED
```

Rules:
- State transitions are explicit and validated.
- Retries reuse an ingestion operation identity and do not duplicate active chunks.
- A new version does not silently overwrite the prior immutable version.
- A document is searchable only when its active version is READY.
- Deletion immediately disables retrieval, then asynchronously removes derived index records and applies the configured object-retention policy.
- Failed processing is visible and retryable.

## 7. Core domain entities

- **Tenant** — organization boundary.
- **User** — authenticated principal belonging to a tenant.
- **Membership** — user role and tenant membership.
- **Collection** — permission boundary for a set of knowledge assets.
- **CollectionMembership** — access grant for a user or role.
- **Document** — logical document identity.
- **DocumentVersion** — immutable uploaded revision and processing state.
- **Chunk** — extracted content segment with provenance and optional embedding.
- **IngestionJob** — asynchronous processing attempt and status.
- **Conversation** — user-owned question/answer history.
- **Answer** — generated response and evidence references.
- **Citation** — validated reference to a retrieved chunk.
- **AuditEvent** — security and lifecycle event.

## 8. Retrieval flow

1. Validate request and authenticated principal.
2. Resolve requested collections and authorize access.
3. Normalize query and select retrieval configuration.
4. Execute lexical and vector search with identical authorization filters.
5. Fuse candidate rankings.
6. Rerank if enabled.
7. Apply evidence thresholds and context budget.
8. Generate answer or abstention.
9. Validate all citations against retrieved evidence.
10. Persist permitted conversation metadata and return traceable response.

## 9. Provider interfaces

The following capabilities must be abstracted behind application-owned interfaces:
- Document parser.
- OCR engine.
- Embedding model.
- Reranker.
- Chat/completion model.
- Object storage.
- Background job broker.

Provider adapters must expose health/capability information and normalized errors. Business logic must not depend directly on vendor SDK types.

## 10. Failure handling

- Upload succeeds but job enqueue fails: retain a recoverable upload record and allow safe enqueue retry.
- Parser fails: mark the version FAILED with a sanitized diagnostic; do not expose partial chunks.
- Embedding provider fails: retry according to bounded policy; do not mark version READY.
- Worker restarts: recover queued/expired jobs without duplicating active outputs.
- LLM provider fails: return a controlled service error or configured fallback; never fabricate a successful answer.
- Citation validation fails: reject or downgrade the answer to an explicit safe failure.
- Tenant context missing: deny the operation.

## 11. Security boundaries

- Untrusted file bytes and extracted text are treated as data, not instructions.
- Prompt injection in documents must not override system policy or tool permissions.
- The initial product does not execute tools or external actions based on retrieved document instructions.
- Secrets are supplied through environment configuration and never committed.
- File downloads and citation previews re-check authorization.
- Logs must avoid raw document content and sensitive prompt data by default.

## 12. Performance and quality measurement

No throughput or latency claim is made before a reproducible baseline exists. The evaluation harness will measure:
- Recall@K and MRR for retrieval.
- nDCG@K where graded relevance labels exist.
- Citation resolution rate.
- Citation precision / evidence support.
- Answer abstention behavior on unanswerable questions.
- Ingestion throughput and per-stage latency.
- Query latency by retrieval stage.
- Resource use under a documented corpus and hardware profile.

## 13. Deployment evolution

Milestone 1: Docker Compose, one API service, one worker, PostgreSQL, Redis, and object storage.

Later decisions about horizontal scaling, orchestration, external vector databases, distributed queues, and shared services are deferred until measured requirements justify them.
