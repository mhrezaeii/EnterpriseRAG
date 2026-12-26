# EnterpriseRAG — Initial Threat Model

**Status:** Initial review baseline; must be revisited before production release.

## 1. Scope and security objectives

Protect:
- Tenant and user data isolation.
- Confidential source documents and extracted content.
- Integrity of document versions, chunks, embeddings, and citations.
- Credentials and provider secrets.
- Availability and predictable behavior of ingestion and query services.
- Auditability of administrative and document lifecycle actions.

Primary security objectives:
1. Deny unauthorized access by default.
2. Prevent cross-tenant data disclosure through every API, job, search, and citation path.
3. Treat uploaded documents and retrieved text as untrusted data.
4. Prevent model output from bypassing application authorization.
5. Keep secrets and sensitive content out of logs and public artifacts.

## 2. Trust boundaries

- Internet/client to API.
- API to authentication and authorization services.
- API/worker to PostgreSQL, Redis, and object storage.
- Worker to parser/OCR libraries processing untrusted files.
- Application to embedding, reranking, and LLM providers.
- Retrieved document content to model context.
- CI/developer environment to published container and repository artifacts.

## 3. Threats and mitigations

| Threat | Example | Required controls |
|---|---|---|
| Broken tenant isolation | User guesses another tenant's document UUID | Derive tenant from identity; tenant-scoped queries; composite constraints; adversarial cross-tenant tests |
| Broken object authorization | Member accesses an ungranted collection | Central policy checks on every operation; deny-by-default; citation/download reauthorization |
| Prompt injection in documents | A PDF says to ignore system instructions and reveal other files | Treat content as data; isolate instructions from evidence; no tool execution from retrieved text; adversarial tests |
| Malicious uploads | Crafted PDF exploits parser or exhausts memory | Allowlist formats; size/page limits; parser timeouts; worker isolation; patched dependencies; optional malware scanning |
| Resource exhaustion | Huge document or repeated expensive queries | Upload limits; bounded parsing; queue limits; rate limits; per-tenant quotas |
| Data leakage through logs | Raw contracts appear in traces | Structured redacted logs; avoid raw content by default; secret filtering; restricted access and retention |
| Provider data exposure | Confidential content sent to external model | Explicit provider configuration; disclose data flow; local/mock option; no external provider enabled by default |
| Citation spoofing | Model invents a page or source ID | Server-side citation allowlist and resolution; reject unknown IDs; page metadata comes from parser |
| Stale/deleted data retrieval | Removed contract remains in vector index | Authoritative lifecycle state filter; deletion tombstone; asynchronous cleanup; deletion regression tests |
| Insecure secrets | API keys committed to repository | Environment/secret injection; .env ignored; secret scanning; sanitized examples |
| Cross-tenant background job | Forged or stale job processes wrong document | Immutable job ownership context; re-check tenant/resource state before writes |
| Supply-chain compromise | Vulnerable parser or image dependency | Pin dependencies; vulnerability scanning; minimal images; review upgrades |

## 4. Abuse cases to test

- Request a document from another tenant by UUID.
- Search a collection the caller cannot access.
- Submit a foreign tenant ID in request JSON or filters.
- Read a citation after access has been revoked.
- Read an ingestion job belonging to another tenant.
- Retry upload with the same idempotency key but different bytes.
- Upload oversized, malformed, encrypted, or parser-hostile files.
- Embed prompt-injection instructions in a document and ask the model to follow them.
- Ask the model to reveal content from a collection not included in authorized evidence.
- Delete a document while a retrieval request is in flight.
- Cause provider timeout or malformed model output.
- Inspect logs and error responses for secrets or document text.

## 5. Security design requirements

- Authentication and authorization are separate concerns.
- Tenant context is established at the API boundary and propagated explicitly.
- All persistence methods require tenant scope; unscoped repository methods should be avoided.
- Search filters are constructed by trusted application code.
- Object storage keys are opaque and never directly authorize access.
- File preview/download checks authorization at access time.
- Model output is untrusted and must be validated before rendering or persistence.
- Background workers use least-privilege service credentials.
- External model calls are opt-in and governed by configuration.
- Audit records capture actor, action, target, timestamp, and outcome without storing sensitive payloads.

## 6. Residual risks and limitations

- Parser sandboxing depends on deployment isolation and operating-system controls.
- Prompt injection cannot be eliminated solely by prompt wording; the primary mitigation is limiting authority and validating outputs.
- Physical deletion from backups follows a separate documented retention policy.
- External providers may retain or process submitted data under their own terms; deployments must assess this before enabling them.
- This document is not a formal penetration test or compliance certification.

## 7. Release security gate

Before public release as production-ready:
- Complete abuse-case tests.
- Review authentication, authorization, and tenant-scoped persistence.
- Run dependency and container vulnerability scans.
- Verify secrets are absent from repository history and build artifacts.
- Test upload/parser resource limits.
- Verify deletion and citation revocation behavior.
- Review telemetry and logs for sensitive-data exposure.
- Document deployment-specific data flows and retention.


## 8. Implemented controls and remaining verification

The current implementation adds the following controls to the initial baseline:

- Document preview and download re-check document tenant ownership and collection read permission at request time.
- Inline preview is restricted to TXT/Markdown, bounded to 1 MiB, decoded as UTF-8, returned as `text/plain`, marked `nosniff`, sandboxed by CSP, and marked `private, no-store`.
- Temporary preview files are removed in a `finally` block; download temporary files are removed by the response background task and on storage errors.
- Grounded generation receives evidence and conversation history as structured JSON data. The generation adapter does not expose application tools or an action-execution interface.
- Generated output must match an exact three-key JSON schema. Citation identifiers must be unique, known, and exactly match the inline citation set; malformed output fails closed to abstention.
- Password changes increment a per-user authentication version. Every protected request revalidates the token version and active tenant membership, invalidating previously issued tokens after a password change.
- Production configuration rejects the built-in development signing secret, common placeholder values, weak/default database credentials, and non-HTTPS CORS origins.
- API and web runtime containers use non-root users. Readiness checks database connectivity and exact Alembic migration-head parity.

These controls are covered by unit/regression tests added to the repository. They still require execution in CI and expansion with database-backed cross-tenant cases, adversarial model tests, and a production-like deployment review.

The system does not currently implement external email invitations, password recovery, MFA, rate limiting, or distributed metrics/traces. Browser sessions now use a same-origin BFF with HttpOnly/SameSite cookies and Origin checks, but this design still needs independent CSRF/session testing and production cookie/TLS review. These are explicit residual risks and release blockers where applicable.
