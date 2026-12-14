# EnterpriseRAG — API Contracts

**Status:** Proposed v0.1 contract  
**Base path:** `/api/v1`  
**Format:** JSON unless endpoint is a multipart upload

## 1. Contract conventions

- All endpoints except health/readiness require authentication.
- Tenant context is derived from the authenticated principal and membership, never trusted from a caller-supplied tenant ID.
- IDs are UUID strings.
- Timestamps use ISO 8601 UTC.
- Pagination uses `limit` and opaque `cursor` where applicable.
- Mutating requests accept an `Idempotency-Key` header when retries could duplicate work.
- Responses include a `request_id` for support and trace correlation.
- Unknown fields are rejected for security-sensitive inputs unless explicitly documented otherwise.

## 2. Common response envelope

Successful resource response:

```json
{
  "data": {},
  "request_id": "018f0000-0000-7000-8000-000000000001"
}
```

Collection response:

```json
{
  "data": [],
  "page": { "next_cursor": null },
  "request_id": "018f0000-0000-7000-8000-000000000001"
}
```

Error response:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The request is invalid.",
    "details": [
      { "field": "name", "reason": "must not be empty" }
    ]
  },
  "request_id": "018f0000-0000-7000-8000-000000000001"
}
```

Error messages must not disclose whether an inaccessible cross-tenant resource exists.

## 3. Error codes

| HTTP | Code | Meaning |
|---|---|---|
| 400 | BAD_REQUEST | Malformed request |
| 401 | UNAUTHENTICATED | Missing or invalid credentials |
| 403 | FORBIDDEN | Authenticated but action is not permitted |
| 404 | NOT_FOUND | Resource absent or intentionally concealed |
| 409 | CONFLICT | State or idempotency conflict |
| 413 | FILE_TOO_LARGE | Upload exceeds configured limit |
| 415 | UNSUPPORTED_MEDIA_TYPE | Unsupported file type |
| 422 | VALIDATION_ERROR | Schema or semantic validation failed |
| 429 | RATE_LIMITED | Caller exceeded request limit |
| 500 | INTERNAL_ERROR | Unexpected server failure |
| 502 | PROVIDER_ERROR | Upstream model/parser provider failed |
| 503 | SERVICE_UNAVAILABLE | Required dependency unavailable |

## 4. Endpoints

### Create collection
`POST /collections`

Request:
```json
{ "name": "Supplier Contracts", "description": "Approved supplier agreements" }
```

Response data:
```json
{ "id": "uuid", "name": "Supplier Contracts", "slug": "supplier-contracts", "created_at": "2026-01-01T00:00:00Z" }
```

### List collections
`GET /collections?limit=50&cursor=...`

Returns only collections visible to the authenticated principal. Organization owners/admins see all tenant collections; members see only collections with an explicit read or write grant.

### Manage collection access

Only organization owners/admins may manage collection grants.

- `GET /collections/{collection_id}/access` — list grants.
- `POST /collections/{collection_id}/access` — create or update a grant.

Request:
```json
{ "user_id": "uuid", "permission": "read" }
```

Permission is `read` or `write`. A write grant also permits reading. `DELETE /collections/{collection_id}/access/{user_id}` revokes access. The target user must already be an active member of the same tenant.

### Upload document
`POST /documents` — multipart/form-data

Fields:
- `file`: required binary file.
- `collection_id`: required UUID.
- `title`: optional display title.

Headers:
- `Idempotency-Key`: recommended for retry-safe clients.

Response data:
```json
{
  "document_id": "uuid",
  "version_id": "uuid",
  "job_id": "uuid",
  "state": "QUEUED"
}
```

### List documents
`GET /documents?collection_id=uuid&state=READY&limit=50&cursor=...`

Only authorized documents are returned.

### Get document
`GET /documents/{document_id}`

Returns metadata, active version, processing state, and permitted diagnostics. Does not expose object storage credentials or internal paths.

### Delete document
`DELETE /documents/{document_id}`

Returns:
```json
{ "document_id": "uuid", "state": "DELETION_PENDING" }
```

Retrieval exclusion must take effect before asynchronous physical cleanup.

### Search
`POST /search`

Requires a bearer token. Search is scoped to the authenticated tenant and only collections the caller is authorized to read. A cross-tenant or unauthorized collection is concealed with a 404 response.

Request:
```json
{
  "query": "termination clause for supplier agreements",
  "collection_ids": ["uuid"],
  "limit": 10
}
```

Response:
```json
{
  "query": "termination clause for supplier agreements",
  "mode": "hybrid",
  "results": [
    {
      "chunk_id": "uuid",
      "document_id": "uuid",
      "content": "Either party may terminate...",
      "score": 0.031,
      "page_start": 12,
      "page_end": 12,
      "section": "Termination"
    }
  ]
}
```

When no embedding provider is configured, the endpoint returns `mode: "lexical"`. With a configured compatible provider and indexed vectors, it returns `mode: "hybrid"`. Scores are retrieval diagnostics, not calibrated probabilities. A collection outside the caller's access scope is concealed with a 404 response.

### Ask question
`POST /answers`

Request:
```json
{
  "question": "What are the termination conditions?",
  "collection_ids": ["uuid"],
  "conversation_id": null
}
```

Response data:
```json
{
  "answer": "The agreement allows termination ...",
  "status": "ANSWERED",
  "citations": [
    {
      "citation_id": "uuid",
      "document_id": "uuid",
      "document_version_id": "uuid",
      "chunk_id": "uuid",
      "filename": "supplier-agreement.pdf",
      "page_number": 12,
      "quote": "Either party may terminate..."
    }
  ],
  "conversation_id": "uuid"
}
```

When evidence is insufficient:
```json
{
  "answer": "I could not find sufficient evidence in the selected documents.",
  "status": "INSUFFICIENT_EVIDENCE",
  "citations": [],
  "conversation_id": "uuid"
}
```

### Get ingestion job
`GET /jobs/{job_id}`

Returns state, timestamps, attempt count, and sanitized error code/message. Job access is tenant- and resource-authorized.

### List audit events
`GET /audit-events?resource_type=document&limit=50&cursor=...`

Requires an administrative permission. Sensitive content and secrets are excluded.

## 5. Health endpoints

- `GET /health/live`: process is alive; no dependency checks.
- `GET /health/ready`: required dependencies are available and migrations are current.

Health endpoints expose no secrets, connection strings, or internal infrastructure details.

## 6. Contract rules

- API schemas are the source of truth; OpenAPI is generated from implementation and checked in CI.
- Breaking changes require an API version change or documented compatibility plan.
- Authorization failures must not leak cross-tenant resource metadata.
- Citation resolution must re-check access at read time.
- Search and answer endpoints must never accept caller-supplied authorization filters as authoritative.
