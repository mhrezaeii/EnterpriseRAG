# Nine-Phase Execution Record — EnterpriseRAG

**Execution branch:** `main`  
**Policy:** no feature branch creation; every implementation change is committed directly to `main`.  
**CI policy:** inspect the final CI state only after the implementation and external acceptance prerequisites for all nine phases are complete.  
**Current decision:** implementation work is in progress; no production release is approved.

## Phase 1 — CI Recovery

- [x] Correct the identified Python formatting defects in the document preview endpoint.
- [x] Add test and integration coverage required by subsequent phases.
- [ ] Verify the final Backend CI, Frontend CI, and full-stack E2E workflows on the final commit.
- [ ] Resolve every CI failure and record the successful run IDs.

**Exit gate:** all required checks pass on the same final `main` commit.

## Phase 2 — Secure Document Preview and Download

- [x] Re-check document tenant ownership and collection read permission at request time.
- [x] Keep inline preview restricted to bounded TXT/Markdown content.
- [x] Apply safe response headers and temporary-file cleanup.
- [x] Add unit regression tests for tenant scoping, denied permissions, headers, and cleanup.
- [x] Add PostgreSQL integration tests for cross-tenant IDs and member collection grants.
- [ ] Confirm the tests pass in Backend CI.

**Exit gate:** PostgreSQL authorization tests and security regression suite pass.

## Phase 3 — Prompt-Injection Defense

- [x] Explicitly classify retrieved evidence and conversation history as untrusted data.
- [x] Keep the generation adapter free of application tool/action execution.
- [x] Enforce exact output schema and strict citation-set validation; fail closed on malformed output.
- [x] Add tests for injected evidence, unknown citations, duplicates, malformed JSON, and unsupported fields.
- [ ] Run adversarial cases against the selected real generation provider and review false-accept/false-abstain behavior.

**External prerequisite:** a selected generation provider/model and permission-cleared adversarial evaluation cases.

## Phase 4 — Account and Membership Lifecycle

- [x] Add password change with current-password verification.
- [x] Increment per-user authentication version and reject older access tokens.
- [x] Add existing registered users to a tenant with owner/admin role boundaries.
- [x] Preserve owner safeguards and audit membership changes.
- [x] Add member management, audit view, and password settings to the workspace.
- [ ] Implement secure external invitations, account recovery, and MFA after selecting an email/identity delivery design.
- [ ] Confirm all lifecycle tests pass in CI.

**External prerequisite:** decision on email delivery and MFA/recovery policy for production.

## Phase 5 — Reranker Integration

- [x] Keep the provider-neutral reranker interface and Cohere-compatible adapter.
- [x] Forward endpoint, model, key, and timeout settings into the API container.
- [x] Handle non-positive limits and reject malformed provider responses.
- [x] Add factory, adapter, and fallback regression tests.
- [ ] Benchmark a configured reranker against RRF/lexical/vector baselines on a representative labelled corpus.

**External prerequisite:** configured reranker endpoint/model and labelled evaluation data.

## Phase 6 — Frontend Integration

- [x] Add registration/login and collection/document management.
- [x] Add upload status, authenticated preview/download/delete, search, grounded answers, and citation display.
- [x] Add conversation history, member management, and audit views.
- [x] Add a same-origin Next.js BFF using HttpOnly/SameSite cookies, server-side token forwarding, Origin checks, and session restoration.
- [x] Add browser security response headers.
- [x] Add Playwright full-stack acceptance tests for registration, ingestion, retrieval, cookie behavior, and tenant isolation.
- [ ] Pass the full-stack E2E workflow and resolve failures.
- [ ] Complete independent BFF/CSRF/session review.

**Exit gate:** browser tests pass on a clean Compose deployment and security review accepts the session model.

## Phase 7 — Evaluation

- [x] Provide retrieval evaluation and live PostgreSQL benchmark runners.
- [x] Add a synthetic PostgreSQL benchmark smoke test with tenant/collection scope validation.
- [x] Record ranking metrics and latency summaries for supported strategies.
- [ ] Build/approve a representative, human-labelled evaluation corpus with documented provenance and access permissions.
- [ ] Run lexical, vector, hybrid, reranked, answer-quality, citation, abstention, and adversarial evaluations.
- [ ] Archive reproducible results and acceptance thresholds.

**External prerequisite:** a reviewed human-labelled corpus. Synthetic smoke data is not production quality evidence.

## Phase 8 — Production Readiness

- [x] Run API/web containers as non-root users.
- [x] Reject placeholder production secrets, weak database passwords, and insecure production CORS origins.
- [x] Bind published service ports to loopback by default.
- [x] Make readiness verify database connectivity and Alembic migration parity.
- [x] Add opt-in authenticated Prometheus API request/latency metrics.
- [x] Add PostgreSQL backup/restore scripts and a CI recovery smoke test.
- [x] Add a production deployment/recovery runbook.
- [x] Configure CodeQL and Dependabot.
- [ ] Verify successful backup/restore CI execution and object-storage recovery strategy.
- [ ] Add worker metrics, distributed tracing, alerting, and ingress rate limits.
- [ ] Run vulnerability/secret/container scans and independent security review.
- [ ] Run target-concurrency load/soak tests on a production-like deployment.

**External prerequisite:** target deployment environment, monitoring/ingress design, and operational sign-off.

## Phase 9 — Release and Documentation

- [x] Update README, API contracts, roadmap, threat model, and changelog.
- [x] Add production runbook and evidence-based release checklist.
- [x] Add automated full-stack and recovery workflows.
- [ ] Verify all workflows on the final commit.
- [ ] Record release commit SHA, migration head, image digests, evaluation evidence, and security findings.
- [ ] Obtain product/security/operations approval.

**Exit gate:** every required checklist item in `docs/RELEASE_CHECKLIST.md` is evidenced and approved.

---

## Current execution rule

Do not claim a phase complete merely because code or a workflow file exists. A phase closes only after its exit gate passes. The final CI review is intentionally deferred until all implementation and external prerequisites are satisfied.
