# TIMELORE AI SYSTEM

Formerly CORTEXX AI Workforce.

A modular data-operations and multi-agent workspace. This repository is being migrated incrementally from the original FastAPI MVP to a high-performance split architecture.

## Selected stack
- Web: React + TypeScript + Vite
- Control plane: Node.js + NestJS
- AI/data plane: Python + FastAPI
- Orchestration: LangGraph (workflow state) + CrewAI (bounded specialist execution)
- Model runtime: Ollama (optional local inference)
- Storage: PostgreSQL (operational source of truth), MongoDB (document/context records), Redis (cache/queue)
- Local infrastructure: Docker Compose

## Compatibility
The original root `app.py` MVP remains in place during migration. Existing CSV/XLSX upload, profiling, deterministic cleaning, SQLite export, descriptive analytics and ZIP bundle endpoints are not removed. Migration is additive; no destructive database migration is performed. The separate `CORTEXX-TRANSFORMER-1` repository is out of scope.

## Run legacy MVP
Python 3.11+:
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```
Open http://127.0.0.1:8000.

## Migration status
- Phase 0: repository and legacy MVP audit — complete.
- Phase 1: React/Vite frontend, NestJS control plane and FastAPI compatibility facade — implemented; CI build checks pass.
- Phase 2: shared data operations and legacy route extraction — implemented; regression tests in CI.
- Phase 3: SQLAlchemy/Alembic operational schema, MongoDB document repository and Redis adapters — foundation implemented; PostgreSQL and Redis service integration tests are now in CI.
- Phase 4: LangGraph deterministic data-quality workflow — initial slice implemented; CrewAI specialist runtime remains future work; local Ollama chat is delivered through the model gateway.
- Phase 5: independent deterministic agent runtime — four executable specialists; broader agent coverage remains future work.
- Phase 6: PostgreSQL durable job lifecycle, JWT-protected project/job API, owner-scoped status/cancellation and live PostgreSQL integration — merged to main in PR #13.
- Phase 7: Redis Streams consumer groups, lease-aware workers, retries, dead-letter handling and PostgreSQL recovery polling — merged to main in PR #18.
- Phase 8: identity API foundation (PostgreSQL users, registration/login, rotating refresh sessions, logout, password change and role-guarded admin listing) — merged to main in PR #24; email verification, credential rate limiting and operator bootstrap for the first admin remain pending.
- Phase 9: authenticated Ollama model discovery and local chat — merged to main in PR #25; remote model providers remain pending.\n- Phase 10: staged deployment and production hardening — pending.

### Run the LangGraph workflow API
The AI/data plane exposes a synchronous JSON-record workflow for bounded inputs (up to 10,000 rows):
```bash
curl -X POST http://localhost:8001/workflows/data-quality/run \
  -H "Content-Type: application/json" \
  -d '{"source_name":"orders.json","records":[{"Order ID":1,"Amount":10},{"Order ID":2,"Amount":null}]}'
```
The response includes a profile, cleaned records, descriptive analytics, quality-gate result and invoked agent IDs. This initial workflow is deterministic and does not require Ollama or a paid model API.


### Run an independent agent
The AI/data plane exposes `POST /agents/execute` for the first four deterministic independent handlers:
- `A04`: data profiling
- `A05`: data cleaning
- `A12`: quality assurance
- `A13`: descriptive analytics

Example request:
```bash
curl -X POST http://127.0.0.1:8001/agents/execute \
  -H "Content-Type: application/json" \
  -d '{"agent_id":"A04","records":[{"amount":10},{"amount":null}]}'
```
Other registry agents are not advertised as independently executable until their handlers exist. This runtime does not require a paid model API and does not execute arbitrary code or SQL.

### Durable jobs API (Phase 6)

The AI engine exposes owner-scoped job endpoints through the NestJS gateway:
- `POST /api/projects` — create a project for the authenticated subject.
- `POST /api/projects/{project_id}/jobs` — enqueue a supported job type (`data_quality` only in this slice); requires `Idempotency-Key`.
- `GET /api/jobs/{job_id}` — retrieve a job owned by the authenticated subject.
- `DELETE /api/jobs/{job_id}` — cancel a queued job or request cooperative cancellation of a running job.

All routes require an HS256 JWT bearer token. The API verifies the signature, `sub`, and `exp`; optional issuer and audience checks are enabled with `CORTEXX_JWT_ISSUER` and `CORTEXX_JWT_AUDIENCE`. The token issuer must use the same secret configured as `CORTEXX_JWT_SECRET`. This repository does not issue user tokens or include a login/identity-provider flow; connect a trusted identity provider before exposing the gateway beyond a private environment.

For local Compose, set a strong secret before starting services (PowerShell example):
```powershell
$env:CORTEXX_JWT_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(48))")
docker compose up --build
```
The AI-engine container applies Alembic migrations before starting. Its host port is loopback-only; external clients should use the NestJS gateway. The default local PostgreSQL password is for development only and must be overridden outside a disposable local environment.

The endpoints return `202 Accepted` for job submission. PostgreSQL is the durable source of truth; Redis Streams dispatches wake-up events to worker consumer groups. Workers use PostgreSQL leases, retries, and recovery polling. The current worker executes `data_quality` jobs only.


### Redis Streams workers (Phase 7)

The Compose stack now includes a separate worker service. Job submission writes a wake-up event to Redis Stream `cortexx:jobs`; workers use consumer group `cortexx-workers`. PostgreSQL remains authoritative for job state and worker leases.

- Consumer groups distribute new stream messages across worker instances.
- Workers reclaim stale pending messages with `XAUTOCLAIM`.
- Every execution must obtain a PostgreSQL lease; the Redis message alone never grants execution rights.
- Leases are renewed every 15 seconds with a 60-second expiry.
- Transient failures use durable exponential retry scheduling (1, 2, 4... seconds, capped at 5 minutes); exhausted jobs are written to `cortexx:jobs:dead`.
- Workers poll PostgreSQL on a timer even while Redis has a continuous stream of messages, recovering due retries and jobs if Redis loses an event or restarts.
- Running cancellation is cooperative: the worker keeps its lease while the current workflow finishes, then records the cancellation.
- Worker shutdown has a 90-second Compose grace period.

Scale local workers with:
```bash
docker compose up --build --scale worker=3
```
Each container generates a distinct consumer identity unless `WORKER_ID` is explicitly configured. The current worker supports the `data_quality` job type; other job types are rejected by the API or dead-lettered if inserted outside the API.

See `docs/architecture/STACK_MIGRATION.md`. Do not treat planned agents as implemented. Render free instances have resource and ephemeral-storage limits; the complete distributed topology needs separately provisioned services.


### Local Ollama model gateway (Phase 9)

The authenticated AI/data plane exposes:
- `GET /api/models` — list models installed in the configured Ollama service.
- `POST /api/models/chat` — send a bounded conversation to an installed model.

Ollama is an optional Compose profile and is not started by the default stack. Start it explicitly, then pull a model:

```bash
docker compose --profile models up --build -d
docker compose exec ollama ollama pull qwen2.5:3b
```

The web workbench discovers installed models and reports provider-unavailable states. Chat is currently synchronous; streaming and remote model providers are follow-up work. Model weights are not silently downloaded by Compose.


### Persistent TIMELORE workbench sessions (Phase 10)

Authenticated workbench APIs persist sessions and messages in PostgreSQL:
- `GET/POST /api/workbench/sessions`
- `GET /api/workbench/sessions/{session_id}`
- `POST /api/workbench/sessions/{session_id}/messages`
- `GET /api/projects` and `GET /api/jobs` restore owner-scoped workspace and task history.

Session and message queries enforce account ownership. Chat history is restored after signing in; assistant messages are saved only after the Ollama stream completes successfully. Remote providers and streamed agent/job event timelines remain follow-up work.


### Streaming local-model chat

The workbench uses `POST /api/models/chat/stream` to receive newline-delimited JSON token events from Ollama. The NestJS gateway forwards the response stream without buffering. Assistant text is persisted to the active PostgreSQL session only after the provider emits a successful completion event; interrupted or failed streams are not saved as completed assistant messages.


## IDE workspace (Phase 5)

The authenticated web workbench includes a project-scoped IDE workspace backed by the artifact API:

- Browse uploaded project artifacts and inspect extracted text.
- Create JSON drafts and edit TXT, Markdown, SQL, JSON and CSV files.
- Save edits as new immutable artifact revisions; existing artifacts are not overwritten.
- Upload supported CSV, JSON, TXT, Markdown, SQL, PDF, DOCX, XLSX and PPTX files.
- Submit JSON record arrays to the durable multi-agent job type and inspect worker status and results in the execution console.

The browser console is an execution-status view, not an arbitrary host shell. Multi-agent runs are validated and executed by the existing authenticated PostgreSQL/Redis worker pipeline. PDF and office-document previews are read-only; edits are saved only for text formats.

