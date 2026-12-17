# Stack Migration Plan

## Target boundaries
- React/Vite: browser client.
- NestJS: control plane (API boundary, identity/RBAC, agent catalog, job lifecycle, realtime notifications).
- FastAPI: AI/data plane (ingestion, parsing, cleaning, analytics, exports, workflow/model execution).
- LangGraph: top-level stateful workflow, checkpoints, retries and human approval.
- CrewAI: bounded specialist-team execution invoked by LangGraph nodes; not a competing scheduler.
- Ollama: optional local model provider. Deterministic operations never require an LLM.
- PostgreSQL: operational source of truth.
- MongoDB: flexible extracted document/context payloads.
- Redis: ephemeral cache, queue and coordination only.

## Phase gates
### Phase 0 — Audit (complete)
Confirmed root `app.py` is the current FastAPI MVP. Captured current upload, profile, clean, SQLite, analytics, download and 20-agent registry behavior. Existing Render start command uses `app:app`, matching the root module; no deployment changes in this phase.

### Phase 1 — Frontend and service boundaries (in progress)
Add React/Vite, NestJS control-plane endpoints, FastAPI compatibility facade, agent registry, Docker Compose and CI. Keep root MVP untouched.
Acceptance: frontend build, gateway compile, FastAPI import/compile, Compose validation and legacy regression tests.

### Phase 2 — Extract legacy capabilities (implementation in progress)
The first extraction is now committed under `cortexx_core/`:
- `data.py`: CSV/XLSX parsing, safe filenames, profiling, deterministic cleaning and descriptive analytics.
- `workspaces.py`: validated workspace path resolution and source/active dataframe loading.
- `reports.py`: provenance-aware ZIP bundle construction.
- Root `app.py` remains the HTTP compatibility layer and delegates those operations to the extracted services.
- Existing endpoint paths and response payload shapes are retained; tests cover legacy route contracts, cleaning parity, analytics and workspace-ID validation.

Remaining in this phase: move SQLite persistence behind a repository interface, add upload/clean/download integration tests, verify the complete CI run and run a local Docker Compose smoke test.

### Phase 3 — Persistence (foundation implemented; integration pending)
- SQLAlchemy async models and ownership-scoped repositories for projects/jobs/workspaces/workflow runs/audit events.
- Alembic baseline migration creates the operational schema.
- MongoDB repository stores extracted structures/context only; source-file bytes remain outside MongoDB.
- Redis adapter provides TTL cache and Streams enqueue operations. PostgreSQL remains the durable job ledger.
- SQLite+aiosqlite is retained as a lightweight test/development backend.
- Compose injects local database endpoints into the AI/data-plane container and waits for healthy dependencies.
- CI tests repository ownership and idempotency using in-memory SQLite and runs `alembic upgrade head` against an isolated SQLite database.
- Local migration command: `DATABASE_URL=postgresql+asyncpg://<user>:<password>@<host>:5432/<database> alembic upgrade head` (use the configured PostgreSQL URL only after the target database is provisioned).

Remaining: run CI, validate migration against PostgreSQL and MongoDB/Redis containers, implement authenticated API wiring and outbox/recovery semantics. These adapters are not yet used by the live legacy routes; no production database is connected and no data has been migrated.

### Phase 4 — Agent orchestration
Add LangGraph graphs and checkpointing. Invoke CrewAI from bounded graph nodes. Add optional Ollama provider with timeout, concurrency and resource limits. Require deterministic fallback and human approval for consequential actions.

### Phase 5 — Verification
Run API contract, data parity, retry/recovery, load and resource tests. Measure p50/p95 latency, throughput, memory and queue wait time.

### Phase 6 — Staged deployment
Deploy web, gateway, AI/data plane and persistent databases separately. The full topology is not a single free Render service.

## Data ownership
| Store | Authoritative data |
|---|---|
| PostgreSQL | users, projects, jobs, workflow metadata, audit events |
| MongoDB | extracted document structures and flexible context |
| Redis | cache, locks and ephemeral queue state |
| Artifact storage | source/generated files; object storage required for durable production artifacts |

## Security
Use service-to-service auth, workspace authorization, upload limits, generated storage names, path confinement, parameterized DB access, bounded concurrency, timeouts and secret management. Never execute uploaded SQL/macros/scripts or log credentials/document contents.


### Phase 4 — LangGraph workflow orchestration (initial slice)
- Added a deterministic LangGraph data-quality graph: validate → profile → clean → descriptive analytics → quality gate.
- Exposed `POST /workflows/data-quality/run` on the AI/data plane for bounded JSON-record inputs (maximum 10,000 rows).
- The response includes normalized output, profile/analytics, quality-gate result and the agent IDs actually invoked (A04, A05, A13, A12).
- Workflow logic is deterministic and does not require an LLM, paid API key, or Ollama service.
- LangGraph is installed in the AI engine image; tests cover the graph's successful and invalid-input paths.

Remaining: persist workflow/job lifecycle through PostgreSQL, enqueue long-running work through Redis, implement independent-agent execution contracts, and add optional Ollama/CrewAI runtimes behind explicit configuration. This endpoint is synchronous and intended for bounded jobs only.
