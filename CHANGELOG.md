# Changelog

All notable changes to EnterpriseRAG are documented here.

## Unreleased

- Added authenticated document preview and download with tenant/collection permission checks, bounded text preview, secure headers, and temporary-file cleanup.
- Added password-change session revocation through a per-user authentication version.
- Added organization member enrollment for existing accounts, role boundaries, and membership audit events.
- Added optional Cohere-compatible reranking configuration through Docker Compose.
- Added a same-origin Next.js BFF with HttpOnly/SameSite session cookies and server-side API proxying.
- Added an API-connected workspace for collections, documents, search, grounded answers, citations, conversation history, members, and audit events.
- Added migration-aware readiness checks and opt-in authenticated Prometheus API metrics.
- Hardened container runtime users, production environment validation, loopback-only published ports, and PostgreSQL backup/restore scripts.
- Added Playwright full-stack acceptance tests, PostgreSQL recovery smoke checks, CodeQL, and Dependabot configuration.
- Added production and release runbooks/checklists.

### Not yet released / outstanding

- Human-labelled representative evaluation data and measured production retrieval/answer quality.
- Independent adversarial model, BFF/CSRF, and penetration testing.
- Worker metrics, distributed tracing, alerting, ingress rate limits, MFA, and account recovery.
- Object-storage backup/restore drills, production load/soak tests, and operational sign-off.
