# Remaining implementation milestones

This register separates verified implementation from planned work. A feature is not complete merely because a registry entry, interface, adapter, or design document exists.

## M2 — Identity, authentication and authorization

Current evidence: no account-registration, login, refresh-session, revocation, or role-enforcement routes were found on `main`.

- [x] Add isolated password-hashing and signed access-token primitives.
- [ ] Persist users and refresh sessions in PostgreSQL.
- [ ] Add registration, login, refresh rotation, logout and password-change APIs.
- [ ] Add account status, email-verification policy and credential throttling.
- [ ] Enforce user/admin/service roles at gateway and AI-engine boundaries.
- [ ] Add audit events and cross-user isolation tests.
- [ ] Document secret generation and rotation.

The primitives in `cortexx_core/security.py` are not a complete authentication system. They are not wired to HTTP routes and do not persist or revoke tokens.

## M3 — Durable jobs

Current evidence: PostgreSQL schema and repository foundation exist; durable job API and full lifecycle must be verified against the current default branch.

- [ ] Persist queued, running, succeeded, failed, cancelled and retry-scheduled transitions.
- [ ] Add transactional state transitions, idempotency and ownership checks.
- [ ] Add lease/heartbeat and stale-job recovery.
- [ ] Add API pagination and status/result retrieval.
- [ ] Run real PostgreSQL integration tests.

## M4 — Redis Streams workers

- [ ] Verify consumer-group creation and pending-entry recovery.
- [ ] Implement bounded retries, backoff and dead-letter handling.
- [ ] Make handlers idempotent and acknowledge only after durable completion.
- [ ] Add graceful shutdown, concurrency limits and worker health.
- [ ] Run real Redis/PostgreSQL integration and failure-recovery tests.

## M5 — Multi-agent orchestration and model routing

- [ ] Define typed agent contracts, permissions, budgets and timeouts.
- [ ] Implement specialist agents for document, extraction, data, frontend, backend and QA work.
- [ ] Add LangGraph workflow state, checkpointing and human approval gates.
- [ ] Add CrewAI teams only where they provide measurable value.
- [ ] Add optional Ollama provider with health checks and model capability registry.
- [ ] Enforce tool allowlists, workspace boundaries and execution budgets.

## M6 — Document intelligence

- [ ] Implement PDF/DOCX/XLSX/PPTX/CSV/JSON/TXT ingestion and validation.
- [ ] Add OCR for scanned documents and image inputs.
- [ ] Implement document generation with templates, provenance and versioning.
- [ ] Add extraction schemas, confidence and reviewable validation errors.
- [ ] Add secure file storage, signed downloads and retention policy.
- [ ] Add format-specific regression fixtures.

## M7 — Data engineering and analytics

- [ ] Implement upload-to-job ingestion with size/type limits.
- [ ] Add schema inference, profiling, deterministic cleaning and quality rules.
- [ ] Add SQL generation behind read-only, allowlisted query execution.
- [ ] Add CSV/XLSX/JSON/SQL export with formula-injection protections.
- [ ] Add lineage, dataset versions and reproducible transformation metadata.

## M8 — Workforce dashboard

- [ ] Replace placeholder controls with authenticated API-backed workflows.
- [ ] Add agent catalogue, task submission, live job status and run history.
- [ ] Add document centre, dataset workspace, workflow builder and audit view.
- [ ] Add user/role administration and model/provider settings.
- [ ] Add loading, empty, error and permission-denied states.
- [ ] Add frontend unit and end-to-end tests.

## M9 — Security and quality

- [ ] Add threat model and abuse-case review.
- [ ] Add dependency, secret, container and static-analysis checks.
- [ ] Test tenant isolation, authorization, upload limits and injection boundaries.
- [ ] Add integration, end-to-end, load and resilience suites.
- [ ] Define backup/restore and incident procedures.

## M10 — Production deployment

- [ ] Create and validate a Render Blueprint for the selected service topology.
- [ ] Configure secrets through Render environment settings, never repository files.
- [ ] Verify database persistence, migrations, health checks and deploy rollback.
- [ ] Add structured logs, metrics, alerting and backup verification.
- [ ] Run production smoke tests and document operational limits.

## Pull-request and completion policy

Each milestone must be implemented in a focused branch and PR. Required CI must pass; review findings must be addressed; integration tests must exercise real dependencies where required. Merge only after those gates pass. Deployment and any paid resource creation require separate approval.

## Current scope of this PR

This PR adds only reusable password-hashing and access-token primitives plus unit tests. It does not claim to deliver the complete M2 identity system or any later milestone.
