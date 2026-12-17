# CORTEXX AI Workforce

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
- Phase 1: frontend and service boundaries — in progress.
- Phase 2: extract legacy data operations into FastAPI modules — pending.
- Phase 3: PostgreSQL/MongoDB/Redis adapters — pending.
- Phase 4: LangGraph/CrewAI/Ollama adapters — pending.
- Phase 5: regression, load and resilience testing — pending.
- Phase 6: staged deployment — pending.

See `docs/architecture/STACK_MIGRATION.md`. Do not treat planned agents as implemented. Render free instances have resource and ephemeral-storage limits; the complete distributed topology needs separately provisioned services.
