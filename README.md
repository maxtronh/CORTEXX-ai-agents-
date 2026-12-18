# TIMELORE AI SYSTEM

> A modular AI workforce for reliable, coordinated execution of data and business workflows.


TIMELORE AI SYSTEM is a modular data-operations and multi-agent platform. It is being migrated incrementally from the original FastAPI MVP to a split architecture with a React web interface, NestJS control plane, and Python AI/data plane.

## Selected stack
- Web: React + TypeScript + Vite
- Control plane: Node.js + NestJS
- AI/data plane: Python + FastAPI
- Orchestration: LangGraph (workflow state) + CrewAI (bounded specialist execution)
- Model runtime: Ollama (optional local inference)
- Storage: PostgreSQL (operational source of truth), MongoDB (document/context records), Redis (cache/queue)
- Local infrastructure: Docker Compose

## Compatibility
The original root `app.py` MVP remains in place during migration. Existing CSV/XLSX upload, profiling, deterministic cleaning, SQLite export, descriptive analytics and ZIP bundle endpoints are not removed. Migration is additive; no destructive database migration is performed. The separate NASA/open-data transformer repository is a distinct project and is out of scope for TIMELORE AI SYSTEM.

## Run legacy MVP
Python 3.11+:
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```
Open http://127.0.0.1:8000.

## Migration status
- Phase 0: repository and legacy MVP audit — complete.
- Phase 1: React/Vite frontend, NestJS control plane and FastAPI compatibility facade — implemented; CI build checks pass.
- Phase 2: shared data operations and legacy route extraction — implemented; regression tests in CI.
- Phase 3: SQLAlchemy/Alembic operational schema, MongoDB extracted-document repository and Redis cache/queue adapters — foundation implemented; real-service integration and API wiring pending.
- Phase 4: LangGraph deterministic data-quality workflow — initial slice implemented; CrewAI specialist runtime and optional Ollama inference pending.
- Phase 5: Docker Compose smoke, real database integration, regression, load and resilience testing — pending.
- Phase 6: staged deployment — pending.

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

See `docs/architecture/STACK_MIGRATION.md`. Do not treat planned agents as implemented. Render free instances have resource and ephemeral-storage limits; the complete distributed topology needs separately provisioned services.
