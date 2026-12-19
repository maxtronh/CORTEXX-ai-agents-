<p align="center">
  <img src="assets/timelore-neural-banner.svg" alt="TIMELORE AI — holographic neural network banner" width="100%">
</p>

<h1 align="center">TIMELORE AI SYSTEM</h1>
<p align="center"><strong>THE AUTONOMOUS INTELLIGENCE ECOSYSTEM</strong></p>
<p align="center">BUILD · REASON · REMEMBER · COLLABORATE · EVOLVE</p>

<p align="center">
  <a href="https://github.com/maxtronh/CORTEXX-ai-agents-/actions/workflows/ci.yml"><img src="https://github.com/maxtronh/CORTEXX-ai-agents-/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <a href="https://github.com/maxtronh/CORTEXX-ai-agents-/stargazers"><img src="https://img.shields.io/github/stars/maxtronh/CORTEXX-ai-agents-?style=flat&logo=github&color=0b9c9b" alt="GitHub stars"></a>
  <a href="https://github.com/maxtronh/CORTEXX-ai-agents-/forks"><img src="https://img.shields.io/github/forks/maxtronh/CORTEXX-ai-agents-?style=flat&logo=git&color=087e8b" alt="GitHub forks"></a>
  <a href="https://github.com/maxtronh/CORTEXX-ai-agents-/issues"><img src="https://img.shields.io/github/issues/maxtronh/CORTEXX-ai-agents-?style=flat&color=159eaa" alt="Open issues"></a>
  <a href="https://timelore-ai-web.vercel.app"><img src="https://img.shields.io/badge/Web%20Preview-Online%20link-087e8b?style=flat&logo=vercel&logoColor=white" alt="Web preview link"></a>
</p>

> Formerly **CORTEXX AI Workforce**. TIMELORE is a modular, local-first data-operations and multi-agent workspace. This repository is actively evolving; the deployment described below is a development preview, not a production-ready service.

## ✦ System overview

TIMELORE brings together a modern web workbench, a NestJS control plane, a FastAPI AI/data plane, durable PostgreSQL state, Redis coordination and local Ollama inference.

## ◈ Architecture

```mermaid
flowchart TB
    U[User] --> WEB[React + TypeScript + Vite]
    WEB --> API[NestJS Control Plane]
    API --> AI[FastAPI AI / Data Plane]
    AI --> MODEL[Ollama Local Model Runtime]
    AI --> WF[LangGraph Workflow State]
    WF --> SPEC[CrewAI Bounded Specialist Execution]
    API --> PG[(PostgreSQL Durable State)]
    API --> REDIS[(Redis Coordination / Queues)]
    AI --> DOC[(MongoDB Document / Context Records)]
    AI --> ART[Artifact Services]
```

## ⚡ Technology constellation

| Layer | Technology |
|---|---|
| Web workbench | React, TypeScript, Vite |
| Control plane | Node.js, NestJS |
| AI / data plane | Python, FastAPI |
| Workflow orchestration | LangGraph; CrewAI for bounded specialist execution |
| Local model runtime | Ollama |
| Durable operational state | PostgreSQL |
| Coordination and queues | Redis |
| Document/context records | MongoDB |
| Local infrastructure | Docker Compose |

## 🧭 Engineering principles

- **Local-first inference:** Ollama is the model runtime boundary; model weights are pulled locally and never committed to Git.
- **Durable state first:** PostgreSQL is the operational source of truth; Redis supports coordination and queues.
- **Bounded orchestration:** LangGraph owns top-level workflow state; CrewAI is used only for justified specialist collaboration.
- **Additive migration:** the legacy `app.py` MVP remains compatible while the modular architecture evolves.
- **Safe execution:** uploaded SQL, scripts and user files must never become unrestricted host commands.

## 🚀 Quick start

### Run the legacy MVP

Python 3.11+:

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```

Open http://127.0.0.1:8000.

### Run local infrastructure

Set a strong JWT secret before starting the stack. In PowerShell:

```powershell
$env:CORTEXX_JWT_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(48))")
docker compose up --build
```

Pull the initial local models:

```powershell
./scripts/pull-local-models.ps1
```

Optional OCR model:

```powershell
./scripts/pull-local-models.ps1 -IncludeOcr
```

## 🧠 Local model strategy

The initial local catalogue includes Qwen3 4B, Granite 4.0 Micro, Nomic Embed Text v1.5 and optional GLM-OCR. Model availability and hardware suitability depend on the host machine.

See [Local Model Strategy](docs/models/LOCAL_MODEL_STRATEGY.md).

## 📊 Verification and project status

The CI workflow currently defines Python compile checks, PostgreSQL and SQLite migration validation, pytest, frontend and gateway builds, Docker Compose validation and image builds. The live badge above reflects GitHub Actions for `main`; it is not a claim that every capability is production-ready.

The model evaluation script provides repeatable smoke checks, latency and response-size measurements. It is **not** a validated accuracy or safety benchmark.

## 🌐 Preview

The public web preview is available at [timelore-ai-web.vercel.app](https://timelore-ai-web.vercel.app). The authenticated MVP API preview is separate and uses HTTP Basic authentication. Render free services have ephemeral filesystems and do not host local Ollama weights or durable background workers. This is a development preview, not a production deployment with durable user data.

## 🗺️ Documentation

- [Architecture and stack migration](docs/architecture/STACK_MIGRATION.md)
- [Project identity](docs/PROJECT_IDENTITY.md)
- [Local model strategy](docs/models/LOCAL_MODEL_STRATEGY.md)
- [GitHub visual identity and profile README setup](docs/github/PROFILE_README.md)

## 🔐 Compatibility and scope

The original root `app.py` MVP remains in place during migration. Existing CSV/XLSX upload, profiling, deterministic cleaning, SQLite export, descriptive analytics and ZIP bundle endpoints are preserved. Migration is additive; no destructive database migration is performed. The separate `CORTEXX-TRANSFORMER-1` repository remains out of scope.

---

<p align="center"><sub>TIMELORE AI · Built in the open · Designed to evolve responsibly</sub></p>
