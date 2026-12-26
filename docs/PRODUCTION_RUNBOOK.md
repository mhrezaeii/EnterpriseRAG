# EnterpriseRAG — Production Deployment and Recovery Runbook

**Status:** Operational baseline; this is not a production-readiness certification.

## 1. Required deployment configuration

1. Copy the repository-root `.env.example` to `.env`.
2. Replace every placeholder. Use a unique random `SECRET_KEY` of at least 32 characters and a database password of at least 16 characters.
3. Set `ENVIRONMENT=production`.
4. Set `DATABASE_URL` to the URL-encoded credentials and database host used by the Compose PostgreSQL service.
5. Set `CORS_ALLOWED_ORIGINS` to a JSON array containing only explicit HTTPS origins for any direct browser-to-API clients.
6. Set `ENTERPRISERAG_API_INTERNAL_URL` to the API URL reachable from the web container (Compose default: `http://api:8000/api/v1`). The browser uses the same-origin Next.js BFF rather than calling this internal URL directly.
7. Configure TLS termination, firewall rules, provider credentials, S3-compatible storage, and external secret management outside this Compose file.

The application rejects the built-in development signing secret, common placeholder secrets, weak/default database passwords, and non-HTTPS production CORS origins.

## 2. Start and verify

```bash
docker compose config --quiet
docker compose up --build --detach --wait
docker compose ps
curl --fail https://api.example.com/health/live
curl --fail https://api.example.com/health/ready
```

Readiness returns success only when PostgreSQL is reachable and the database's applied Alembic revisions exactly match the migration heads shipped with the application.

The API and web runtime containers run as non-root users. Published database, API, and web ports bind to `127.0.0.1` by default; place a host-level TLS reverse proxy in front of the web port. Do not change these bindings to `0.0.0.0` without an explicit firewall/private-network design. Keep PostgreSQL and object-storage ports private; do not expose database ports to the public internet.

## 3. Backups

Create a custom-format database backup:

```bash
bash scripts/backup-postgres.sh
```

The script writes into `./backups` by default, creates the directory with restrictive permissions, and uses `pg_dump --format=custom`. Encrypt backups at rest, copy them to an independent location, define retention, and restrict access. The script does not back up S3-compatible document objects; configure versioning/replication or a separate object-storage backup policy.

## 4. Restore

Restore is destructive. First stop API and worker writes, select and verify the backup, and confirm the target database. Then:

```bash
RESTORE_CONFIRM=YES bash scripts/restore-postgres.sh ./backups/enterprise_rag_YYYYMMDDTHHMMSSZ.dump
```

After restore:
- Run `docker compose up --detach` and verify `/health/ready`.
- Verify tenant, collection, document, membership, and audit counts.
- Verify object-storage references and sample document downloads.
- Run a tenant-scoped search and verify citations.
- Record the recovery timestamp and any data loss window.

A successful command is not proof of a successful disaster-recovery exercise. Perform and document a restore drill before production use.

## 5. Security and operational limitations

- Browser authentication now uses a same-origin Next.js BFF, HttpOnly/SameSite cookie, server-side token forwarding, and Origin checks on mutating requests. This design still requires independent CSRF/session review, cookie-domain/TLS validation, rate limiting, and abuse monitoring before production use.
- Email invitations, password reset/recovery, MFA, rate limiting, and automated abuse controls are not implemented.
- The API exposes bounded-cardinality Prometheus request counters and latency histograms at `/metrics` when `METRICS_ENABLED=true` and a strong `METRICS_TOKEN` is configured. The endpoint requires `Authorization: Bearer <METRICS_TOKEN>`; keep it on a private monitoring network. Metrics are process-local and cover API HTTP traffic only; worker metrics, distributed traces, alerting, and dashboards remain outstanding. Structured request logs use route templates and request IDs, not raw request bodies.
- Dependency/container/secret scans and independent penetration testing remain required.
- The evaluation harness exists, but representative permission-cleared human-labelled corpora and measured results are still required.
- Backup scripts cover PostgreSQL only. Object storage, encryption key management, and off-site retention require separate operational controls.
- Prompt injection is a residual model risk. The initial system does not expose tools to the generation provider, treats history/evidence as untrusted data, validates exact citation sets, and abstains on malformed output; this is not a guarantee that every model will resist every adversarial prompt.

Do not describe the deployment as production-ready until the outstanding controls, restore drills, security review, load tests, and reviewed-corpus evaluation are complete.
