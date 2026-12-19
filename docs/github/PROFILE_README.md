<!--
TIMELORE profile README starter.
To activate it, create a PUBLIC repository named exactly "maxtronh" under the maxtronh account,
then copy this file's contents into that repository's README.md.
The profile repository cannot be created through the currently available GitHub connection.
-->

<p align="center">
  <img src="https://raw.githubusercontent.com/maxtronh/CORTEXX-ai-agents-/feat/github-holographic-showcase/assets/timelore-neural-banner.svg" alt="TIMELORE AI holographic neural banner" width="100%">
</p>

<h1 align="center">TIMELORE AI</h1>
<p align="center"><strong>THE AUTONOMOUS INTELLIGENCE ECOSYSTEM</strong></p>
<p align="center">Build · Reason · Remember · Collaborate · Evolve</p>

<p align="center">
  <a href="https://github.com/maxtronh/CORTEXX-ai-agents-"><img alt="Repository" src="https://img.shields.io/badge/Explore-TIMELORE-0b9c9b?style=for-the-badge&logo=github&logoColor=white"></a>
  <a href="https://timelore-ai-web.vercel.app"><img alt="Web preview" src="https://img.shields.io/badge/Visit-Web%20Preview-087e8b?style=for-the-badge&logo=vercel&logoColor=white"></a>
</p>

## What is TIMELORE?

TIMELORE is a modular, local-first AI and data-operations workspace. Its architecture combines a web workbench, API control plane, AI/data services, durable job state, workflow orchestration and local model inference.

## Architecture at a glance

```mermaid
flowchart LR
    U[User] --> W[React + TypeScript Workbench]
    W --> C[NestJS Control Plane]
    C --> A[FastAPI AI / Data Plane]
    A --> O[Ollama Local Model Runtime]
    A --> L[LangGraph Workflows]
    L --> S[CrewAI Bounded Specialists]
    C --> P[(PostgreSQL Durable State)]
    C --> R[(Redis Coordination)]
    A --> M[(MongoDB Context Records)]
```

## Engineering principles

- Local-first inference through Ollama; model weights stay outside Git.
- PostgreSQL is the durable operational source of truth.
- Redis is used for coordination and queueing, not as the durable job ledger.
- LangGraph owns top-level workflow state; CrewAI is reserved for bounded specialist collaboration.
- Existing MVP compatibility is preserved during additive migration.

## Technology

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/React-20232A?style=flat-square&logo=react&logoColor=61DAFB">
  <img alt="NestJS" src="https://img.shields.io/badge/NestJS-E0234E?style=flat-square&logo=nestjs&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white">
  <img alt="Redis" src="https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white">
  <img alt="Ollama" src="https://img.shields.io/badge/Ollama-111111?style=flat-square&logo=ollama&logoColor=white">
</p>

## Explore

- [TIMELORE source repository](https://github.com/maxtronh/CORTEXX-ai-agents-)
- [Technical architecture and migration](https://github.com/maxtronh/CORTEXX-ai-agents-/tree/main/docs/architecture)
- [Local model strategy](https://github.com/maxtronh/CORTEXX-ai-agents-/blob/main/docs/models/LOCAL_MODEL_STRATEGY.md)
- [Live web preview](https://timelore-ai-web.vercel.app)

<p align="center"><sub>Built in the open. Designed to evolve responsibly.</sub></p>
