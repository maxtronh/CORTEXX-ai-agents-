# TIMELORE AI — Phase 2: Durable Job Event Streaming

**Implementation branch:** `feat/durable-job-event-streams`  
**Dependency:** Phase 0 audit PR #39, stacked on deployment PR #38  
**Scope:** Persist job lifecycle events and stream them to authenticated workbench clients.  
**Status:** Implementation complete; GitHub Actions passed all four required jobs on the current implementation head. Manual review and merge remain pending.

## 1. Objective

Replace the workbench's polling-only execution narrative with an authenticated, resumable stream of persisted job lifecycle events. PostgreSQL remains the source of truth. Redis continues to coordinate job dispatch and is not used as the event-history database.

## 2. Architecture

```mermaid
flowchart LR
  UI[React Workbench] -->|Bearer + Last-Event-ID| GW[NestJS Gateway]
  GW -->|SSE proxy| API[FastAPI Job API]
  API --> PG[(PostgreSQL Job Events)]
  WORKER[Durable Worker] --> REPO[Job Repository]
  REPO --> PG
  API -->|ordered event batches| GW
  GW -->|text/event-stream| UI
```

## 3. Event lifecycle

The repository writes job state changes and their event records in the same PostgreSQL transaction.

| Event | Trigger | Safe payload |
| --- | --- | --- |
| `job.created` | Job accepted | Job type |
| `job.started` | Worker claims a lease | Worker ID and attempt number |
| `job.progress` | Progress changes | Progress percentage |
| `job.retry_scheduled` | Attempt fails but retry remains | Status, attempt, error code and next retry time |
| `job.cancel_requested` | Owner requests cancellation during execution | Current status |
| `job.cancelled` | Queued cancellation, worker acknowledgement or expired cancelled lease | Status or safe reason |
| `job.completed` | Worker completes successfully | Terminal status |
| `job.failed` | Terminal failure or expired final lease | Safe error code/reason |

Event IDs are monotonically increasing database-generated integers. Clients resume by sending `Last-Event-ID`. Event queries are scoped by both job ID and owner ID.

## 4. API contract

### FastAPI

- `GET /api/jobs/{job_id}/events`
- Requires a valid bearer token.
- Optional `Last-Event-ID: <integer>` header.
- Returns `text/event-stream`.
- Emits each event as an SSE `id`, `event`, and JSON `data` frame.
- Emits a terminal marker when the job is already terminal and no more events remain.
- Returns 404 for jobs not owned by the authenticated user.

### NestJS gateway

- `GET /api/jobs/{jobId}/events`
- Forwards authorization and a valid event cursor.
- Streams upstream chunks without buffering the complete response.
- Cancels the upstream request when the browser disconnects.

## 5. Frontend behavior

The Task Runs inspector subscribes to the selected job's event stream using the authenticated bearer token. It:
- displays persisted events in database order;
- reconnects after transient disconnects using the last received event ID;
- stops after a terminal event;
- shows connection errors rather than inventing progress;
- retains the existing job-state refresh as a reconciliation fallback.

## 6. Sequence diagram

```mermaid
sequenceDiagram
  participant User
  participant UI as React Workbench
  participant GW as NestJS Gateway
  participant API as FastAPI
  participant DB as PostgreSQL
  participant Worker

  User->>UI: Select a job
  UI->>GW: GET /api/jobs/{id}/events + Bearer
  GW->>API: Forward SSE request
  API->>DB: Verify job ownership
  loop Until terminal or disconnect
    API->>DB: Read events after cursor
    DB-->>API: Ordered owner-scoped events
    API-->>GW: SSE frames
    GW-->>UI: Stream frames without buffering
    Worker->>DB: Commit state + event atomically
  end
  UI->>UI: Reconnect with Last-Event-ID if interrupted
```

## 7. Safety and reliability constraints

- Event reads are scoped to the authenticated owner and job.
- The event table cascades with its parent job.
- Event payloads contain safe lifecycle metadata, not job input, generated output, credentials or raw exception messages.
- PostgreSQL is authoritative; Redis outages do not erase event history.
- SSE disconnects release upstream resources.
- Clients deduplicate by event ID and bound in-memory history.
- Existing polling remains available for state reconciliation.
- No arbitrary shell execution or deployment permissions are introduced by this phase.

## 8. Verification plan

- Unit/API tests for event creation and lifecycle ordering.
- Owner isolation tests for event streams.
- SSE frame and terminal-marker tests.
- Worker lifecycle event tests.
- PostgreSQL and SQLite Alembic migration validation.
- Python test suite, frontend build, gateway build and Docker Compose image build.
- Manual review of cancellation and reconnect behavior before merge.

## 9. Remaining work

This phase completes durable job event history and a live workbench timeline. It does not yet complete model-chat cancellation/resumption or a unified streaming event bus for all LangGraph specialist-agent steps. Those remain separate acceptance criteria before M11 can be marked complete.
