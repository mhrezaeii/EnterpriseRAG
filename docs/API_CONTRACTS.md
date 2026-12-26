# EnterpriseRAG — API Contracts

**Status:** Implemented API contracts, v0.1 (implementation remains authoritative)  
**Base path:** `/api/v1`  
**Format:** JSON unless an endpoint is a multipart upload

## 1. Contract conventions

- Registration and login are public; all other application endpoints require authentication. Health/readiness endpoints are public and expose no sensitive dependency details.
- Tenant context is derived from the authenticated principal and active membership, never trusted from a caller-supplied tenant ID.
- IDs are UUID strings; timestamps use ISO 8601 UTC.
- Mutating requests that can be retried should support idempotency before production release.
- Error messages must not disclose whether an inaccessible cross-tenant resource exists.

## 2. Authentication and authorization

Protected endpoints require `Authorization: Bearer <access_token>`. Tenant and user identity are extracted from signed token claims and the active membership is revalidated on each request. Access tokens carry a user authentication-version claim; changing the password increments that version and invalidates all previously issued access tokens for the user. Collection search is limited to the caller's authorized collections. Conversation resources are additionally restricted to the user who created them in the active tenant.

### Change password
`POST /auth/change-password`

Requires a valid access token and the current password.

Request:
```json
{
  "current_password": "current-password",
  "new_password": "a-different-password-with-12-chars"
}
```

The new password must contain at least 12 characters and differ from the current password. A successful request returns `204 No Content`, writes a tenant-scoped audit event, increments the user's authentication version, and invalidates all previously issued access tokens. The user must sign in again.

## 3. Organization membership and audit

- `GET /members` — list users in the active tenant.
- `POST /members` — add an already-registered user by email as a member or admin. Only an owner may grant the admin role; external email invitations are not implemented.
- `PATCH /members/{user_id}` — update an existing member role with owner privilege boundaries and last-owner protection.
- `DELETE /members/{user_id}` — remove a member, subject to owner safeguards.
- `GET /audit-events` — list tenant-scoped audit events for owners/admins.

## 4. Search and answers

### Search
`POST /search`

Request:
```json
{
  "query": "termination clause for supplier agreements",
  "collection_ids": ["uuid"],
  "limit": 10,
  "filters": {
    "document_ids": ["uuid"],
    "source_filenames": ["supplier-agreement.pdf"],
    "sections": ["Termination"],
    "page_from": 1,
    "page_to": 20
  }
}
```

The response includes `query`, retrieval `mode`, `diagnostics`, and ranked `results`. A collection outside the caller's access scope is concealed with `404`. Without an embedding provider, search runs in lexical mode; otherwise it uses hybrid retrieval and Reciprocal Rank Fusion.

### Ask question
`POST /answers`

Request uses the same fields as search and accepts an optional `conversation_id`:

```json
{
  "query": "What are the termination conditions?",
  "collection_ids": ["uuid"],
  "limit": 10,
  "conversation_id": "uuid"
}
```

Omit `conversation_id` to create a new conversation automatically. Supply an owned conversation ID to append the question and answer as an ordered turn. The response contains `query`, `answer`, `abstained`, `reason`, validated `citations`, `retrieval_diagnostics`, and the resulting `conversation_id`. When retrieval finds no evidence, the endpoint abstains without invoking a generation provider but still stores the question and abstention result. If evidence exists but generation is not configured or unavailable, the endpoint returns `503` and does not store a partial turn.

## 5. Conversation history

### Create conversation
`POST /conversations`

Request:
```json
{ "title": "Supplier agreement review" }
```

The title is optional; the default is `New conversation`. Returns the conversation ID, title, creation/update timestamps, and message count.

### List conversations
`GET /conversations?limit=30`

Returns the authenticated user's conversations in the active tenant, newest updated first. `limit` is between 1 and 100.

### Get conversation
`GET /conversations/{conversation_id}`

Returns conversation metadata and ordered messages. Each message contains its sequence, role (`user` or `assistant`), content, optional citations, optional retrieval/generation diagnostics, and creation timestamp. A conversation owned by another user or tenant is concealed with `404`.

Conversation records reference the active tenant membership with a composite foreign key. Messages reference their conversation through a tenant-scoped composite foreign key. Deleting a membership cascades to its conversations and messages.

## 6. Document and collection APIs

- `POST /collections` — create a collection (owner/admin).
- `GET /collections` — list collections visible to the authenticated user.
- `GET /collections/{collection_id}/access` — list grants (owner/admin).
- `POST /collections/{collection_id}/access` — create/update a read/write grant (owner/admin).
- `DELETE /collections/{collection_id}/access/{user_id}` — revoke a grant (owner/admin).
- `POST /documents` — upload a supported document to an authorized collection.
- `GET /documents` — list authorized documents.
- `GET /documents/{document_id}` — retrieve authorized document metadata.
- `DELETE /documents/{document_id}` — tombstone a document and enqueue durable source deletion.
- `GET /documents/{document_id}/preview` — permission-checked inline preview for TXT and Markdown only, limited to 1 MiB.
- `GET /documents/{document_id}/download` — permission-checked attachment download with no-store and nosniff headers.

## 7. Health endpoints

- `GET /health/live`: process is alive; no dependency checks.
- `GET /health/ready`: the database is reachable and the applied Alembic revisions exactly match the application's migration heads.

Health endpoints expose no secrets, connection strings, or internal infrastructure details.

## 8. Remaining contract work

- Add cursor pagination and idempotency keys where needed for production clients.
- Add cursor pagination and idempotency keys where needed for production clients.
- Add external email invitations and account recovery only after a secure email-delivery and token lifecycle design is selected.
- Add authorized citation-resolution endpoints that re-check access at read time.
- Replace browser memory-only bearer sessions with a production-grade secure session design.
- Keep OpenAPI generated from implementation and add contract regression checks.
