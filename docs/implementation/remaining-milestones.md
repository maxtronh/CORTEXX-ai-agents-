# TIMELORE AI — Evidence-Based Implementation Milestones

**Last audited:** 2026-12-19  
**Audited baseline:** `main` at `0679e04e5a99aed4c1bc5bd5d3e0361ab167937b`  
**Audit report:** [Phase 0 Repository Audit](../engineering/PHASE_0_REPOSITORY_AUDIT.md)

This register replaces the earlier stale status list. A capability is only marked implemented when the repository contains a real route/handler and relevant tests. “Implemented baseline” does not mean production-ready.

## Status definitions

- **Implemented baseline:** a real implementation and relevant automated tests exist.
- **Partial:** a real vertical slice exists, but acceptance criteria or operational controls remain incomplete.
- **Pending:** implementation evidence is missing.
- **External verification required:** a live service, deployment, resource or operational property cannot be proven from source alone.

## Current milestone status

| Milestone | Status | Current evidence | Remaining work |
| --- | --- | --- | --- |
| M1 — Stack migration and compatibility | Partial | React/Vite, NestJS, FastAPI, Docker Compose and extracted `cortexx_core` services exist; root `app.py` remains. | Complete remaining persistence extraction and validate all compatibility paths against real dependencies. |
| M2 — Identity and access control | Partial — substantial baseline | PostgreSQL user/refresh-session models; register, login, refresh rotation, logout, password change, profile and admin-list APIs; auth middleware and identity tests. | Email verification, password reset, account lifecycle, bootstrap review, abuse controls and broader role/tenant tests. |
| M3 — Durable jobs | Implemented baseline | Project/job APIs, idempotency key, PostgreSQL lifecycle, owner-scoped reads, cancellation, leases, heartbeat and retry state. | Expand event history, pagination, concurrency/race coverage and operational metrics. |
| M4 — Redis Streams workers | Implemented baseline | Redis queue adapter, consumer groups, pending reclaim, acknowledgement, PostgreSQL recovery polling, bounded retries and dead-letter outbox. | Verify long-running cancellation and crash/restart edge cases; integrate PR #38 one-shot mode after review. |
| M5 — Model gateway and multi-agent orchestration | Partial | Ollama model catalogue, chat, streaming, embeddings, deterministic agent runtime and LangGraph specialist workflow. | Add engineering specialists, durable workflow checkpoints, budgets, tool permissions and approval gates. |
| M6 — Document intelligence | Partial | Authenticated artifact upload, metadata, SHA-256, extraction, download and delete for allowlisted formats; image input accepted by OCR model role. | OCR job workflow, generated PDF/DOCX/PPTX, versioning, provenance, malware-safe handling and durable storage abstraction. |
| M7 — Data engineering and analytics | Partial | Legacy CSV/XLSX operations, profiling, cleaning, analytics, quality checks, SQL/visualization/report specifications and multi-agent data workflow. | Upload-to-job lineage, reproducible dataset versions, safe exports, query execution policy and broader format tests. |
| M8 — Workforce dashboard | Partial | React workbench has auth, project/workspace, chat, agent registry, model list, job history and IDE workspace. | Complete real API-backed user journeys, browser E2E tests, accessible responsive states, event streaming and administration screens. |
| M9 — Security and quality | Partial | JWT/password primitives, hashed refresh tokens, owner scoping, request-size limits, auth rate-limit middleware and security tests. | Threat model, SAST, dependency/secret/container scanning, CSP/CSRF decisions, tenant-isolation suite and backup/restore drills. |
| M10 — Production deployment | Pending / external verification required | Vercel frontend and separate Render previews are documented. PR #38 adds a Northflank deployment runbook. | Connected durable service topology, approved infrastructure, secret configuration, persistent storage, live authenticated smoke tests, monitoring and rollback. |

## PR #38 — deployment and registry decoupling

[PR #38](https://github.com/maxtronh/CORTEXX-ai-agents-/pull/38) is open and must be reviewed as the authoritative change for:
- shared agent registry used by the legacy MVP and AI engine;
- serving the agent registry without depending on the legacy API;
- bounded `python worker.py --once` scheduled execution;
- frontend Docker build-time `VITE_CONTROL_API_URL`;
- root `.dockerignore` and Northflank deployment documentation.

The original GitHub Actions run for PR head `3fb8268` passed all four jobs. A follow-up Dockerfile fix at `9836378` added the worker's missing `multi_agent_workflows.py` module and a build-time `import worker` smoke check; its updated run also passed all four jobs: Python checks (including PostgreSQL/SQLite migrations and pytest), frontend build, gateway build and Compose image validation. This is CI evidence for the PR head, not a claim that the PR has merged or deployed. Manual review remains required.

## Remaining production milestones

### M11 — Streaming orchestration and execution events

**Status: Partial — durable job event vertical slice implemented and CI-verified.** Ollama chat streaming is present through FastAPI, NestJS and the frontend. This branch adds PostgreSQL-backed ordered job lifecycle events, owner-scoped SSE reads, gateway streaming proxy, reconnect cursors and a live Task Runs timeline. The current PR head passed Python tests, PostgreSQL/SQLite migrations, frontend build, gateway build and Docker Compose image validation. Manual review remains pending.

See [Phase 2 Durable Job Event Streaming](../engineering/PHASE_2_JOB_EVENT_STREAMING.md).

Remaining:
- explicit user cancellation and upstream disconnect tests for model-chat streams;
- bounded chat context and timeout policy verified end-to-end;
- safe handling of partial/error chat streams and reconnect/resume;
- stream individual LangGraph specialist-agent step events, not only durable job lifecycle events;
- integration and browser E2E tests for SSE reconnect, disconnect and terminal completion.

### M12 — Authentication hardening

**Status: Partial — security audit and current-admin-role checks implemented and CI-verified in Phase 3.** Existing registration, login, refresh rotation/reuse detection, logout, password change, first-admin bootstrap and Redis rate-limit controls are preserved. This branch adds privacy-safe identity audit events and database revalidation of administrator role and active status on the admin user-list endpoint. GitHub Actions run #563 passed Python tests, PostgreSQL/SQLite migrations, frontend build, gateway build and Docker Compose image validation.

See [Phase 3 Identity Security Hardening](../engineering/PHASE_3_IDENTITY_HARDENING.md).

Remaining:
- password reset and email verification with a configured transactional email provider;
- account lifecycle/admin mutation APIs with audited changes;
- trusted-proxy-aware client identity and distributed abuse controls;
- refresh-token cookie/CSRF/CSP architecture decision;
- explicit access-token revocation strategy, MFA/passkeys and broader security review;
- credential rotation and incident runbooks.

### M13 — Artifact and file pipeline

**Status: Partial — pluggable local/S3-compatible storage implemented in Phase 4; CI verification pending.** Artifact metadata remains owner-scoped in PostgreSQL. Upload, download, extraction and delete now use a storage adapter with local-volume and private S3-compatible implementations, SHA-256 metadata, server-side encryption requests and temporary-file cleanup.

See [Phase 4 Durable Artifact Storage](../engineering/PHASE_4_ARTIFACT_STORAGE.md).

Remaining:
- immutable artifact revisions, checksums, provenance and retention;
- robust file signature/type validation and malware-safe handling;
- generated PDF, DOCX and PPTX artifacts;
- OCR pipeline integration and extraction confidence/review states;
- live S3-compatible staging test and backup/restore verification;
- format-specific fixtures, size-limit and failure-recovery tests.

### M14 — Specialist agents and orchestration

**Status: Partial.** The registry contains legacy MVP and independent-runtime agents; a LangGraph data workflow coordinates real specialists.

Remaining:
- planner/architect, frontend, backend, database, QA, security, documentation, DevOps and research agents;
- stable typed input/output schemas and capability declarations;
- per-agent tool allowlists, permissions, budgets, timeouts and model policy;
- durable checkpoints, resumability, retries and approval gates;
- representative end-to-end tests for every agent advertised as implemented.

### M15 — IDE-style autonomous engineering workspace

**Status: Partial.** The existing IDE workspace supports project-scoped artifact browsing/editing and bounded task dispatch.

Remaining:
- isolated Git branch/worktree per code task;
- diff/review and immutable artifact revision integration;
- isolated container execution with CPU, memory, time and network limits;
- command allowlists, path restrictions, secret redaction and audit logs;
- real test/build output and preview lifecycle;
- plan approval, cancel/retry/resume and execution history;
- no unrestricted host shell or production deployment from the agent runtime.

### M16 — Production readiness and release

**Status: Pending / external verification required.**

Remaining:
- complete threat model and security regression suite;
- metrics, tracing, structured logs, alerts and health/readiness checks;
- backup and restore verification, retention and incident runbooks;
- reproducible Docker Compose and staging deployment;
- production topology and cost approval before provisioning;
- migrations, authenticated user-flow smoke tests and rollback verification;
- final CI and independent review on the exact release commit.

## Dependency-aware delivery order

```mermaid
flowchart TD
  M0[M0: Evidence-based audit] --> M1[M1: Review PR #38]
  M1 --> M11[M11: Streaming and events]
  M1 --> M12[M12: Authentication hardening]
  M1 --> M13[M13: Artifact durability]
  M11 --> M14[M14: Specialist engineering agents]
  M12 --> M14
  M13 --> M14
  M14 --> M15[M15: IDE sandbox and approvals]
  M15 --> M16[M16: Production readiness]
```

## Definition of Done for each PR

- Scope, dependencies, acceptance criteria and rollback notes are documented.
- No fake success path or unsupported capability claim is introduced.
- Unit, API, integration and relevant UI tests are added.
- PostgreSQL migrations and supported SQLite tests pass.
- Frontend/gateway build, Python checks and Docker Compose validation pass.
- Security and ownership tests cover changed boundaries.
- README, this tracker, API documentation and Mermaid diagrams are updated.
- CI is green on the exact final PR head.
- Review findings are addressed; review is not claimed when unavailable.
- Merge, destructive data operations, secret changes and production deployment remain approval-gated.

## Autonomous engineering policy

The engineering workforce may analyze, plan, modify isolated feature branches, run tests, repair bounded failures, update documentation and commit verified changes. It must preserve existing work, avoid force-pushes, maintain an execution journal, stop after bounded repeated failures, and request owner approval for protected-branch merges, destructive operations, secret changes and production deployment.
