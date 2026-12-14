# EnterpriseRAG — Domain Model

**Status:** Proposed v0.1 baseline  
**Scope:** Initial single-tenant-aware, multi-tenant-capable release

## 1. Modeling rules

- Every tenant-owned record has a non-null `tenant_id`.
- IDs are opaque UUIDs; clients cannot infer authorization from identifiers.
- Tenant ownership is immutable after creation.
- Document versions are immutable once uploaded; processing state may advance through validated transitions.
- Searchable chunks belong to exactly one document version.
- Citations reference immutable chunks and document versions.
- Deletion makes content unavailable to retrieval immediately; physical cleanup may be asynchronous.
- Timestamps are UTC.
- Database constraints reinforce application authorization and lifecycle rules.

## 2. Entities

| Entity | Purpose | Important fields |
|---|---|---|
| Tenant | Organization boundary | id, name, slug, status, created_at |
| User | Authenticated principal | id, email, display_name, status |
| Membership | User's tenant role | id, tenant_id, user_id, role, status |
| Collection | Knowledge grouping and access boundary | id, tenant_id, name, description, status |
| CollectionGrant | User/role access to collection | id, tenant_id, collection_id, subject_type, subject_id, permission |
| Document | Logical identity of a source document | id, tenant_id, collection_id, title, source_filename, active_version_id, status |
| DocumentVersion | Immutable uploaded revision | id, tenant_id, document_id, version_number, object_key, checksum, media_type, size_bytes, state |
| Chunk | Searchable extracted segment | id, tenant_id, document_id, document_version_id, ordinal, content, content_hash, page_number, section_path, token_count |
| ChunkEmbedding | Vector representation | chunk_id, embedding_model, dimensions, vector |
| IngestionJob | Processing attempt | id, tenant_id, document_version_id, state, attempts, idempotency_key, error_code |
| Conversation | User-owned Q&A session | id, tenant_id, user_id, title |
| Message | Conversation turn | id, tenant_id, conversation_id, role, content, created_at |
| AnswerCitation | Validated evidence reference | id, tenant_id, message_id, chunk_id, document_version_id, quote |
| AuditEvent | Security and lifecycle history | id, tenant_id, actor_user_id, action, resource_type, resource_id, metadata |

## 3. Relationships

- Tenant 1—N Membership, Collection, Document, IngestionJob, Conversation, AuditEvent.
- User 1—N Membership and Conversation.
- Collection 1—N Document and CollectionGrant.
- Document 1—N DocumentVersion; one version may be designated active.
- DocumentVersion 1—N Chunk and IngestionJob.
- Chunk 1—N ChunkEmbedding (allows model migration and re-embedding).
- Conversation 1—N Message.
- Message 1—N AnswerCitation.
- AnswerCitation N—1 Chunk and DocumentVersion.

## 4. Roles and permissions

Initial tenant roles:
- `owner`: full tenant administration and data access.
- `admin`: manage users, collections, documents, and audit views.
- `member`: access only explicitly granted collections; upload/search according to collection grants.

Collection permissions:
- `read`: search, view metadata and authorized citations.
- `contribute`: read plus upload and manage own submitted documents.
- `manage`: read/contribute plus replace and delete documents and manage grants.

Authorization is evaluated as the intersection of tenant membership, tenant status, collection grant, resource state, and requested action. Default is deny.

## 5. Key invariants and constraints

1. Unique membership: `(tenant_id, user_id)`.
2. Unique collection slug/name policy within tenant: `(tenant_id, slug)`.
3. Unique document version: `(tenant_id, document_id, version_number)`.
4. Unique chunk ordinal within version: `(tenant_id, document_version_id, ordinal)`.
5. Unique ingestion idempotency key within tenant.
6. Foreign keys should include tenant ownership where practical, using composite keys to prevent cross-tenant references.
7. A document's active version must belong to that same document and tenant.
8. A citation's chunk and version must agree and belong to the same tenant.
9. Only READY versions of non-deleted documents may participate in retrieval.
10. A document with a pending deletion is excluded from retrieval immediately.

## 6. Document state transitions

```text
UPLOADED -> QUEUED -> PROCESSING -> READY
                          |          |
                          v          v
                        FAILED    SUPERSEDED
                                     |
                                     v
                                  DELETED
```

Retry from FAILED returns to QUEUED with a new attempt record or incremented attempt counter, while preserving idempotency. Invalid transitions are rejected.

## 7. Index and deletion consistency

- Chunk text, lexical representation, and embedding are derived data.
- The canonical source is the immutable document version plus extraction result.
- Re-indexing is repeatable and keyed by version, parser/chunker configuration, and embedding model.
- Deletion first changes the authoritative document/version state so retrieval filters exclude it.
- Background cleanup removes vector and lexical records and applies object retention policy.
- Tests must prove deleted content is not returned during the cleanup window.

## 8. Open decisions

- Whether user accounts are global identities with tenant memberships or tenant-scoped identities. Initial recommendation: global user identity plus membership.
- Whether grants target users, roles, or both in v0.1. Initial recommendation: both, with explicit precedence and deny-by-default.
- Exact vector dimensions depend on the selected embedding adapter.
- Whether to enable PostgreSQL RLS in the first release will be decided in the security review.
