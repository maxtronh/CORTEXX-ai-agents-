# TIMELORE AI SYSTEM — Project Identity

## Official identity

- Product name: TIMELORE AI SYSTEM
- Repository slug target: `timelore-ai-system`
- Product category: modular multi-agent workflow and data-operations platform
- Short description: A modular AI workforce for reliable, coordinated execution of data and business workflows.

## Product direction

TIMELORE AI SYSTEM is intended to coordinate specialized agents through independent execution and orchestrated workflows. The platform is being built around a split architecture:

- Web interface: React, TypeScript, Vite
- Control plane: Node.js and NestJS
- AI/data plane: Python and FastAPI
- Workflow orchestration: LangGraph, with bounded CrewAI specialist execution planned
- Local model runtime: Ollama as an optional integration
- Operational storage: PostgreSQL
- Document/context storage: MongoDB
- Cache and queue coordination: Redis
- Local development: Docker Compose

## Current implementation boundaries

The README and implementation status are the source of truth for what is implemented. Planned agents, model integrations, distributed workers, and deployment capabilities must not be presented as complete until their code and tests exist.

The current PostgreSQL durable-job work is tracked separately in PR #5. Redis dispatch and worker execution are a subsequent phase, not part of the current durable-job API slice.

## Compatibility policy

This branding change is additive. It does not rename database schemas, API routes, Python packages, Docker service identifiers, environment variables, or secrets. Existing `CORTEXX_*` environment variable names remain unchanged until a dedicated compatibility-reviewed migration is designed and tested.

The separate NASA/open-data transformer project is not part of TIMELORE AI SYSTEM.

## Repository rename

The intended GitHub repository slug is `timelore-ai-system`. The GitHub repository rename has not yet been confirmed; keep using the current repository URL until GitHub reports the rename as successful.
