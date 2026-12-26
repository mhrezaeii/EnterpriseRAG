# EnterpriseRAG Release Checklist

**Current release state:** Not approved for production. All unchecked gates require evidence before a release.

## Build and CI

- [ ] Backend CI passes on the exact release commit.
- [ ] Frontend lint, type-check, and production build pass on the exact release commit.
- [ ] Full-stack Playwright workflow passes, including cross-tenant isolation.
- [ ] PostgreSQL backup/restore smoke drill passes.
- [ ] CodeQL findings are reviewed and no unresolved critical/high findings remain.
- [ ] Dependency and container vulnerability scans are reviewed.

## Data and retrieval quality

- [ ] A permission-cleared, representative, human-labelled evaluation corpus is approved.
- [ ] Retrieval metrics (Recall@k, Precision@k, MRR, nDCG) are recorded for lexical, vector, hybrid, and reranked strategies where configured.
- [ ] Reranker quality and latency improvement are demonstrated against the baseline.
- [ ] Grounded-answer correctness, citation precision, abstention behavior, and prompt-injection cases are evaluated with the selected generation provider.
- [ ] Evaluation results and dataset provenance are archived with the release.

## Security and governance

- [ ] Cross-tenant and collection permission regression tests pass against PostgreSQL.
- [ ] Tenant isolation, membership lifecycle, document preview/download, and audit behavior receive independent review.
- [ ] BFF cookie, CSRF/Origin validation, TLS, HSTS, and reverse-proxy behavior are reviewed.
- [ ] Rate limiting, MFA/account recovery policy, secret management, and abuse monitoring are deployed.
- [ ] No production secrets, customer documents, or private evaluation data are present in the release artifact.

## Operations

- [ ] Production secrets and database credentials are unique and stored outside source control.
- [ ] Public ports are restricted; TLS reverse proxy and firewall are verified.
- [ ] PostgreSQL and object-storage backup/restore drills are completed.
- [ ] Retention, deletion, object-storage replication, and recovery-point objectives are documented.
- [ ] Metrics, worker monitoring, distributed tracing, and alerting are operational.
- [ ] Load, concurrency, and soak tests pass at the target workload.
- [ ] Clean installation and upgrade from the previous supported migration head succeed.

## Release approval

- [ ] README, API contracts, architecture, threat model, and production runbook match the shipped code.
- [ ] Demo environment and known limitations are documented.
- [ ] Release commit SHA, migration head, image digests, and test evidence are recorded.
- [ ] Product/security/operations owners approve the release.
