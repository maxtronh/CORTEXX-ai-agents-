# TIMELORE AI — Phase 0 Repository and Engineering Audit

**Audit date:** 2026-12-19  
**Repository:** `maxtronh/CORTEXX-ai-agents-`  
**Audited baseline:** `main` at `0679e04e5a99aed4c1bc5bd5d3e0361ab167937b`  
**Related pending work:** PR #38, head `3fb826853f19d20769627bb61cca9360a834cc44`  
**Audit mode:** Read-only source and GitHub metadata inspection. No production resources or user data were changed.

## 1. Executive summary

TIMELORE is an active multi-service application, not an empty starter repository. The audited `main` branch contains a React/Vite workbench, a NestJS control-plane gateway, a FastAPI AI/data plane, PostgreSQL persistence, Redis-backed job coordination, an Ollama model gateway, deterministic agent handlers, multi-agent workflows, identity APIs, and an artifact API.

The project is not yet production-complete. Several core capabilities exist, but durable deployment, operational security, complete document generation, software-engineering agents, sandboxed code execution, live job events, and end-to-end browser verification remain incomplete or not evidenced by the current repository.

A major documentation defect was found: `docs/implementation/remaining-milestones.md` describes identity and job capabilities as absent even though their routes, repositories, worker code, and tests exist on `main`. That document must be maintained against verified source and CI evidence.

## 2. Repository baseline and change control

- Default branch: `main`.
- Audited main commit: `0679e04` (streaming Ollama model-alias fix).
- One open pull request was found: [PR #38](https://github.com/maxtronh/CORTEXX-ai-agents-/pull/38), “Prepare TIMELORE for Northflank deployment”.
- At initial Phase 0 inspection, PR #38 changed 13 files and proposed shared agent-registry extraction, standalone registry serving, bounded one-shot worker execution, Docker build-argument support, deployment documentation, and README deployment-status corrections. A subsequent deployment review found that the worker image omitted `multi_agent_workflows.py`; a follow-up Dockerfile commit adds that module and a build-time `import worker` smoke check. PR #38 now changes 14 files.
- The original GitHub Actions run for PR #38 head `3fb8268` passed all four jobs: `python-checks`, `frontend-build`, `gateway-build`, and `compose-validation`. The follow-up worker-image fix at `9836378` also passed all four jobs, including the Docker image build with the import smoke check.
- PR #38 remains open and is not part of the audited `main` baseline. Its changes must not be assumed present on `main`.
- CodeRabbit did not provide a completed code review in the observed PR discussion; its bot message stated automatic reviews were unavailable for repositories below its star threshold and later reported a review rate limit. Treat manual review as still required.
- No branch protection or merge action was performed as part of this audit.

## 3. Current architecture

### 3.1 Service responsibilities

| Layer | Current implementation | Verified responsibility |
| --- | --- | --- |
| Web | `apps/web` — React, TypeScript, Vite | Authentication screens, workspace dashboard, persistent chat UI, model selection, job status, agent registry, IDE workspace |
| Control plane | `apps/api-gateway` — NestJS | HTTP gateway/proxy for health, identity, jobs, models, artifacts, agent registry and workbench APIs |
| AI/data plane | `apps/ai-engine` — FastAPI | Identity, jobs, workbench, artifacts, model gateway, agent runtime and workflow endpoints |
| Legacy compatibility | Root `app.py`, `cortexx_core/` | Preserves original CSV/XLSX and data-operations MVP during migration |
| Durable state | PostgreSQL via SQLAlchemy/Alembic | Users, refresh sessions, projects, jobs, workbench sessions/messages and artifact metadata |
| Coordination | Redis Streams | Queue wake-ups, consumer groups and worker coordination; PostgreSQL remains the durable job ledger |
| Model runtime | Ollama | Local model listing, role-based model selection, chat, streaming chat and embeddings |
| Artifact bytes | Configurable local filesystem path | Uploaded file bytes; production durability depends on mounting persistent storage |
| Workflow | LangGraph-based workflow code | Multi-step data-quality and specialist-agent workflows |

### 3.2 Architecture diagram

```mermaid
flowchart TB
  U[User / Browser] --> WEB[React + TypeScript + Vite]
  WEB --> GW[NestJS Control Plane]
  GW --> AI[FastAPI AI and Data Plane]
  GW -->|health, auth, jobs, models, artifacts| AI
  AI --> PG[(PostgreSQL)]
  AI --> REDIS[(Redis Streams)]
  WORKER[Python Durable Worker] --> PG
  WORKER --> REDIS
  WORKER --> WF[LangGraph / Specialist Workflows]
  AI --> OLLAMA[Local Ollama Runtime]
  AI --> FS[(Artifact Storage Volume)]
  LEGACY[Root FastAPI MVP] --> CORE[cortexx_core services]
  AI --> CORE
  WEB -->|streaming chat| GW
```

### 3.3 Key architectural decisions to preserve

1. PostgreSQL is the operational source of truth for durable state.
2. Redis is a coordination/queue layer, not the durable job ledger.
3. Ollama is the local inference boundary in the current model-provider policy.
4. LangGraph owns top-level workflow state; CrewAI should only be introduced for bounded specialist collaboration where justified.
5. Root `app.py` remains a compatibility layer during migration.
6. Uploaded SQL, scripts and user files must never be executed as unrestricted host commands.
7. The separate `CORTEXX-TRANSFORMER-1` repository remains out of scope unless explicitly brought into this project.

## 4. Capability audit

Status meanings:
- **Implemented baseline:** source, route/handler and relevant automated tests exist.
- **Partial:** a real vertical slice exists, but acceptance criteria or production controls remain incomplete.
- **Pending:** no sufficient implementation evidence was found for the complete capability.
- **External verification required:** repository evidence cannot prove a live deployment or operational property.

| Capability | Status | Evidence and remaining work |
| --- | --- | --- |
| Identity | Partial / substantial baseline | Registration, login, refresh rotation, logout, password change, profile and admin-user routes exist. Refresh-token hashes are persisted. Add email verification, password recovery, stronger abuse controls and a complete admin bootstrap review. |
| Authorization | Partial | Bearer authentication and owner-scoped project/job/workbench/artifact operations exist. Expand role enforcement and cross-tenant regression tests across every route and service boundary. |
| Durable jobs | Implemented baseline | Project/job APIs, idempotency key, PostgreSQL job repository, state transitions, leases, heartbeat, cancellation and retry handling exist. Verify all race/recovery cases and add richer event history/pagination where needed. |
| Redis workers | Implemented baseline | Stream consumer-group adapters, pending-entry reclaim, bounded retry/backoff, dead-letter outbox publishing and PostgreSQL recovery polling exist. PR #38 adds a one-shot scheduled-worker mode but is not merged into main. |
| Model gateway | Implemented baseline | Ollama model listing, role routing, model validation, embeddings and NDJSON chat streaming exist. Add stream disconnect/cancellation/timeout integration tests and real model evaluation on target hardware. |
| Persistent chat | Implemented baseline | Workbench sessions/messages are stored in PostgreSQL. Frontend saves assistant messages after a completed stream. Add cancellation, resumable stream semantics and durable run/event linkage. |
| Agent runtime | Partial | Typed bounded agent task/result contracts and deterministic handlers exist. The 20-agent registry differentiates legacy MVP, independent runtime and unavailable agents. Do not interpret the count of 13 “implemented” entries as 13 independent AI coding agents. |
| Multi-agent workflow | Partial | A LangGraph workflow coordinates data profiling, cleaning, analytics, quality, schema, visualization and reporting specialists. Software engineering specialists (frontend/backend/QA/security/DevOps) and general tool execution remain to be built. |
| Artifact pipeline | Partial | Authenticated owner-scoped upload/list/get/download/extract/delete, size limits, extension allowlist and SHA-256 metadata exist. Add durable object-storage abstraction, versioning, retention, malware-safe handling, generated PDF/DOCX/PPTX and OCR workflow integration. |
| IDE workspace | Partial | `IDEWorkspace.tsx` provides project-scoped artifact browsing/editing and a bounded execution console. It is not evidence of a secure autonomous coding sandbox, isolated Git worktree, arbitrary shell execution, or real preview lifecycle. |
| Frontend workbench | Partial | Authenticated workspace, persistent chat, agent registry, model list and job views are wired to APIs. Frontend automated component/E2E coverage and complete responsive workflow verification are not evidenced by the package scripts. |
| Observability | Pending / partial | Application logging and health endpoints exist. Add correlation IDs, metrics, tracing, alerting, queue/worker visibility and operational dashboards. |
| Production deployment | External verification required | A Vercel frontend and separate Render previews are documented. A connected durable backend topology is not verified. PR #38 contains a Northflank runbook, but resources are not provisioned by that PR. |

## 5. Specific defects and risks discovered

### 5.1 Documentation drift

`docs/implementation/remaining-milestones.md` claims registration/login/refresh routes and durable job lifecycle are missing. The current source contradicts those claims. Replace the stale checklist with evidence-based status and keep it synchronized with each milestone PR.

### 5.2 Main branch versus PR #38

On audited `main`, `apps/ai-engine/main.py` still proxies `GET /api/agents` to the legacy API service. PR #38 changes this to the shared registry module and adds a regression test. This is a valid deployment-decoupling improvement, but it must be reviewed and integrated through the existing PR rather than duplicated in another branch.

### 5.3 Streaming is present but not complete

Ollama NDJSON streaming is implemented through FastAPI, proxied through NestJS and consumed by the frontend. The frontend persists the assistant message only after a successful terminal stream event. Remaining work includes explicit user cancellation, disconnect/reconnect semantics, end-to-end timeout tests, and streaming job/agent events. Current job visibility uses periodic polling rather than a durable event stream.

### 5.4 Artifact durability

Artifact metadata is stored in PostgreSQL, while bytes are written to a local storage directory. A persistent volume or object-storage backend is required in production. A database row alone does not guarantee artifact availability after container replacement.

### 5.5 Autonomous coding safety

The current workbench must not be treated as a fully autonomous software engineering runtime. Before enabling code-writing agents, implement isolated worktrees/containers, resource and network limits, path allowlists, secret redaction, command allowlists, audit events, bounded retries and approval gates for protected operations.

### 5.6 CI coverage gaps

The existing CI covers Python compile/tests, PostgreSQL and SQLite Alembic migrations, frontend/gateway builds and Docker Compose configuration/image builds. Add frontend component and browser E2E tests, dependency and secret scanning, SAST, container scanning, API contract tests, load tests and backup/restore verification.

## 6. Dependency-aware delivery roadmap

The next phases should extend existing modules instead of creating parallel implementations.

1. **Phase 0 — Repository audit and status correction:** this document, evidence register and synchronized milestone tracker.
2. **Phase 1 — PR #38 integration gate:** manual code review, verify the successful CI run against the latest head, address review findings and keep the PR open until merge requirements are met. Do not duplicate its registry or worker changes.
3. **Phase 2 — Streaming and execution events:** cancellation, disconnect cleanup, stream completion semantics, job/agent event stream, reconnect and integration tests.
4. **Phase 3 — Identity hardening:** password recovery, email verification, account lifecycle, rate limiting, first-admin bootstrap, cookie/CSRF/CSP decision and tenant isolation.
5. **Phase 4 — Artifact durability and document intelligence:** storage abstraction, versioning, retention, extraction safety, document generation, OCR integration and provenance.
6. **Phase 5 — Software engineering agent runtime:** typed planner/developer/QA/security/documentation/DevOps contracts, tool policy, budgets, sandbox and human approval gates.
7. **Phase 6 — IDE/workbench integration:** connect plans, runs, diffs, worktrees, test logs, artifacts and preview state to real backend contracts.
8. **Phase 7 — Security and operations:** threat model, SAST/dependency/secret/container scanning, metrics, tracing, backups, restore drills and incident runbooks.
9. **Phase 8 — Production release:** provision only approved resources, run migrations, verify all service health checks and authenticated user journeys, then document rollback and recovery.

### Dependency flow

```mermaid
flowchart TD
  P0[Phase 0: Audit and evidence] --> P1[Phase 1: Review PR #38]
  P1 --> P2[Phase 2: Streaming and events]
  P1 --> P3[Phase 3: Identity hardening]
  P1 --> P4[Phase 4: Durable artifacts]
  P2 --> P5[Phase 5: Engineering agent runtime]
  P3 --> P5
  P4 --> P5
  P5 --> P6[Phase 6: IDE integration]
  P6 --> P7[Phase 7: Security and operations]
  P7 --> P8[Phase 8: Production release]
```

## 7. Autonomous engineering operating policy

- Work in a feature branch or isolated worktree; never write directly to `main`.
- Preserve existing uncommitted work and never force-push or rewrite shared history.
- Reuse existing persistence, queue, model and agent adapters.
- Every task must have acceptance criteria, a bounded scope and a rollback note.
- Run focused tests first, then the complete required CI suite.
- A failed test must lead to diagnosis and a bounded repair attempt, not a false success report.
- Keep README, phase tracker, API docs and Mermaid diagrams synchronized with actual code.
- Feature-branch commits are permitted after verification.
- Opening PRs is permitted. Merging PRs, changing protected-branch policy, destructive data operations, secret changes and production deployment remain approval-gated.
- Do not claim a feature, review, test, deployment or release is complete without recorded evidence.

## 8. Phase 0 exit criteria

- [x] Confirm authenticated repository identity and write permissions.
- [x] Capture the audited main commit and open PR state.
- [x] Map the major services and persistence boundaries.
- [x] Identify current implemented, partial and pending capabilities.
- [x] Record CI evidence for the current open PR.
- [x] Identify documentation drift and duplicate-work risks.
- [ ] Merge this audit documentation PR after review.
- [ ] Reconcile the status tracker with subsequent merged implementation PRs.

**Audit conclusion:** TIMELORE has a meaningful functional foundation, but it is not yet a verified production-grade autonomous software engineering platform. The next engineering work should focus on reliable execution events, safe engineering-agent execution, artifact durability, security and a verified connected deployment—not adding superficial agent names or dashboard controls.
