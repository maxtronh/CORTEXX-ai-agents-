# TIMELORE AI SYSTEM

Formerly CORTEXX AI Workforce.

A modular data-operations and multi-agent workspace. The system is built around a React/Vite frontend, NestJS control plane, FastAPI AI/data plane, PostgreSQL durable state, Redis job coordination, and local Ollama inference.

## Selected stack
- Web: React + TypeScript + Vite
- Control plane: Node.js + NestJS
- AI/data plane: Python + FastAPI
- Orchestration: LangGraph (workflow state) + CrewAI (bounded specialist execution)
- Model runtime: Ollama, local-only inference
- Storage: PostgreSQL (operational source of truth), MongoDB (document/context records), Redis (cache/queue)
- Local infrastructure: Docker Compose

## Engineering status and roadmap

TIMELORE is under active phased development. Implemented source code, automated tests, and production readiness are tracked separately; a component or registry entry alone does not mean a production capability is complete.

- [Phase 0 repository and engineering audit](docs/engineering/PHASE_0_REPOSITORY_AUDIT.md)
- [Evidence-based implementation milestones](docs/implementation/remaining-milestones.md)
- [Phase 2 durable job event streaming](docs/engineering/PHASE_2_JOB_EVENT_STREAMING.md)
- [Phase 3 identity security hardening](docs/engineering/PHASE_3_IDENTITY_HARDENING.md)
- [Phase 4 durable artifact storage](docs/engineering/PHASE_4_ARTIFACT_STORAGE.md)
- [Stack migration architecture and phase gates](docs/architecture/STACK_MIGRATION.md)

## Model-provider policy

TIMELORE does not depend on Gemini API or paid hosted inference APIs. Ollama is the local inference boundary. Model weights are pulled into a local Ollama data volume and are never committed to Git. The initial catalogue includes Qwen3 4B, Granite 4.0 Micro, Nomic Embed Text v1.5 and optional GLM-OCR. Qwen2.5-Coder 3B is excluded from the default commercial-oriented model pool because its official repository carries a non-commercial research license unless a separate commercial license is obtained.

See [Local Model Strategy](docs/models/LOCAL_MODEL_STRATEGY.md).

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

## Run local infrastructure
Set a strong JWT secret before starting the stack. In PowerShell:
```powershell
$env:CORTEXX_JWT_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(48))")
docker compose up --build
```

To start Ollama and download the initial local models:
```powershell
./scripts/pull-local-models.ps1
```

Add OCR when needed:
```powershell
./scripts/pull-local-models.ps1 -IncludeOcr
```

The AI engine exposes authenticated model endpoints:
- `GET /api/models` — models installed in Ollama.
- `GET /api/models/catalog` — curated local model catalogue, license status and pull commands.
- `POST /api/models/chat` and `POST /api/models/chat/stream` — local Ollama inference.

Run the repeatable smoke evaluation after pulling models:
```powershell
python apps/ai-engine/model_evaluation.py --models qwen3:4b,granite4:micro
```
The report includes per-task smoke checks, latency and response size. This is not a validated accuracy or safety benchmark.

## Deployment status

The Vercel frontend is deployed at https://timelore-ai-web.vercel.app from the `apps/web` directory. This is a frontend deployment only: the NestJS gateway, FastAPI AI engine, PostgreSQL, Redis worker, persistent artifact storage, and Ollama model runtime are not yet deployed as one connected cloud stack.

The existing static Render preview remains public. The authenticated MVP API preview is deployed separately and uses HTTP Basic authentication. Render free services have ephemeral filesystems and do not host local Ollama weights or durable background workers. Neither preview is a production deployment with durable user data.

See [Northflank deployment runbook](docs/deployment/NORTHFLANK.md) for the staged backend rollout and required environment configuration. Do not expose secrets in repository files or switch the frontend API URL until the public gateway has passed its health and authentication checks.

## Compatibility and architecture

The original root `app.py` MVP remains in place during migration. Existing CSV/XLSX upload, profiling, deterministic cleaning, SQLite export, descriptive analytics and ZIP bundle endpoints are not removed. Migration is additive; no destructive database migration is performed. The separate `CORTEXX-TRANSFORMER-1` repository is out of scope.

See `docs/architecture/STACK_MIGRATION.md` for migration decisions and phase gates.
