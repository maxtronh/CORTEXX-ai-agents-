# TIMELORE deployment on Northflank

## Deployment boundary

This guide targets the current TIMELORE monorepo and its Dockerfiles. It is a deployment runbook, not a claim that cloud resources have already been created. Do not delete or repoint the existing Render preview during migration.

The application has separate frontend, control-plane, AI/data-plane, worker, model-runtime, and persistence processes. The recommended full deployment uses Northflank for backend services and data services. The static frontend can run on Northflank or on Vercel.

## Full deployment topology

| Workload | Source/build configuration | Runtime |
| --- | --- | --- |
| Web frontend | Git repository; build context `apps/web`; Dockerfile `Dockerfile` | HTTP port 80 |
| NestJS control plane | Git repository; build context `apps/api-gateway`; Dockerfile `Dockerfile` | HTTP port 3000; health path `/health` |
| FastAPI AI/data plane | Repository root build context `.`; Dockerfile `apps/ai-engine/Dockerfile` | HTTP port 8001; health path `/health` |
| Durable worker | Northflank scheduled job; same root build context and AI-engine Dockerfile; command `python worker.py --once` | One durable job per run; no public port |
| Ollama model runtime | Container image `ollama/ollama:latest` | Private port 11434; attach persistent storage at `/root/.ollama` |
| PostgreSQL | Northflank PostgreSQL addon | Private database connection |
| Redis | Northflank Redis addon | Private Redis connection |
| Artifact files | Persistent volume attached to AI engine at `/data/artifacts` | Durable artifact storage |

MongoDB is not required to start the current FastAPI lifespan. Keep it deferred until the document/context repository is wired into a production workflow.

The AI engine's agent registry is now served from the shared Python registry module. The normal `/api/agents` endpoint no longer needs the legacy root MVP service. The `/legacy/*` compatibility proxy remains available only when a legacy API URL is configured.

## Service configuration

### Web frontend

- Build context: `apps/web`
- Dockerfile: `Dockerfile`
- Internal port: `80`
- Set the build argument `VITE_CONTROL_API_URL` to the public NestJS gateway URL, including `https://`.
- Do not set the API URL only as a runtime variable: Vite embeds `VITE_*` variables during the image build.

Alternatively, deploy the Vite app on Vercel with root directory `apps/web`, build command `npm run build`, output directory `dist`, and environment variable `VITE_CONTROL_API_URL` set to the public gateway URL.

### NestJS gateway

- Build context: `apps/api-gateway`
- Dockerfile: `Dockerfile`
- Public HTTP port: `3000`
- Health check: `GET /health`
- Runtime variables:
  - `PORT=3000`
  - `AI_ENGINE_URL=http://<private-ai-engine-host>:8001`
  - `WEB_ORIGIN=https://<frontend-domain>`

Use the private service hostname supplied by Northflank; do not guess it or expose the AI engine publicly unless required.

### FastAPI AI/data plane

- Build context: repository root `.`
- Dockerfile: `apps/ai-engine/Dockerfile`
- Public exposure: not required when the NestJS gateway is used.
- Internal port: `8001`
- Health check: `GET /health`
- Mount a persistent volume at `/data/artifacts`.
- Runtime variables:
  - `DATABASE_URL=postgresql+asyncpg://...` (use the PostgreSQL addon's private connection details and preserve the `postgresql+asyncpg` driver prefix).
  - `REDIS_URL=redis://...` (use the Redis addon's private connection details).
  - `CORTEXX_JWT_SECRET` (random secret of at least 32 bytes).
  - `CORTEXX_JWT_ISSUER=cortexx-ai-workforce`
  - `CORTEXX_JWT_AUDIENCE=cortexx-api`
  - `WEB_ORIGINS=https://<frontend-domain>`
  - `OLLAMA_BASE_URL=http://<private-ollama-host>:11434`
  - `ARTIFACT_STORAGE_DIR=/data/artifacts`
  - `LEGACY_API_URL` only if clients still use the `/legacy/*` compatibility proxy.

The Dockerfile applies Alembic migrations before starting Uvicorn. Deploy the AI engine and confirm its health check before starting the worker.

### Durable worker

The worker supports both continuous mode (`python worker.py`) and a bounded single-job mode (`python worker.py --once`). Use a Northflank scheduled job for the Sandbox deployment to avoid consuming a third continuously-running service:

- Job name: `timelore-worker-cron`
- Build context: repository root `/`
- Dockerfile: `/apps/ai-engine/Dockerfile`
- Command override: `python worker.py --once`
- Schedule: `*/15 * * * *` (every 15 minutes for the Neon Free scale-to-zero prototype)
- Concurrency policy: `forbid` (do not start another run while one is active)
- Time limit: start with 900 seconds; increase if the longest supported workflow requires more time.
- Retry limit: 1; durable job leases and retry state remain in PostgreSQL.
- No public port.
- Set the same `DATABASE_URL` and `REDIS_URL` values as the AI engine.
- Set a unique `WORKER_ID` for the scheduled runner if needed.

Each scheduled invocation processes at most one job and exits. This gives up immediate continuous queue consumption in exchange for a bounded job resource; new work may wait up to 15 minutes. The 15-minute cadence also reduces wake-ups against Neon Free, which suspends compute after five minutes idle and includes 100 CU-hours/project/month. Actual usage depends on job duration and interactive traffic, so monitor the Neon usage dashboard. For lower-latency processing or sustained workloads, use a continuous worker and budget for an always-available database instead. Northflank documents cron schedules, concurrency policies, and job time limits in [Run an image once or on a schedule](https://northflank.com/docs/v1/application/run/run-an-image-once-or-on-a-schedule).


### Redis without consuming the Northflank database-addon slot

For a zero-budget prototype, use an external Upstash Redis database instead of a Northflank Redis addon, and reserve the Northflank database addon for PostgreSQL. Upstash currently lists a free Redis tier with 250 MB data, 500K commands/month, and 10 GB monthly bandwidth; its standard Redis protocol is supported over TCP/TLS. Use the TLS connection string in `REDIS_URL` (typically `rediss://default:<password>@<host>:<port>`) and keep it in an encrypted secret. Free-tier limits and inactivity policies apply; this is suitable for development, not an uptime-guaranteed production queue. See [Upstash Redis pricing](https://upstash.com/pricing/redis) and [billing limits](https://upstash.com/docs/redis/overall/billing).

Do not paste a live Redis URL into GitHub, chat, or a public issue. If Redis is unavailable, the worker's PostgreSQL recovery poll can still discover due jobs, but normal Redis queue delivery and rate limiting will be degraded.

### Ollama

- Image: `ollama/ollama:latest`
- Private port: `11434`
- Attach a persistent volume at `/root/.ollama` so downloaded weights survive restarts.
- Configure the AI engine's `OLLAMA_BASE_URL` to the private service hostname.
- In the Ollama service terminal, pull the approved models with `ollama pull qwen3:4b`, `ollama pull granite4:micro`, and `ollama pull nomic-embed-text`. Pull optional OCR with `ollama pull glm-ocr` only when required.
- CPU inference is possible but can be slow. GPU workloads are usage-billed and must not be enabled without checking the projected cost first.

## Model inference cost gate

The model weights in the local Ollama catalogue are open-source downloads, but running inference in a cloud environment still consumes CPU/GPU resources. Hugging Face Inference Providers does not include monthly credits for Free accounts; hosted inference requires purchased credits or an eligible paid plan. See [Hugging Face Inference Providers pricing](https://huggingface.co/docs/inference-providers/main/pricing).

For a ₹0 deployment, keep the model runtime on the development machine with Ollama and use the cloud deployment for the frontend, API, database, and scheduled worker. The cloud AI engine will not be able to reach a developer machine's `localhost`; model chat is therefore not available from the hosted frontend until a reachable model endpoint is configured. Do not provision a GPU or enable paid inference without a separate cost decision.

## Secrets and data safety

- Store secrets in Northflank secret groups; never commit credentials to Git.
- Generate `CORTEXX_JWT_SECRET` locally, for example with Python's `secrets.token_urlsafe(48)`.
- Keep PostgreSQL and Redis private; do not expose their ports publicly.
- Keep the artifact volume persistent and back it up before production use.
- Set spending alerts and review the resource plan before creating GPU workloads.

## Plan limits and cost gate

Northflank's Developer Sandbox currently includes two services, two jobs, one database addon, and up to $20/month of Northflank Cloud resource usage. A valid payment method is required. The two backend services can be the gateway and AI engine; the bounded worker can run as one scheduled job. Use external Neon Postgres and Upstash Redis to avoid consuming the single Northflank database-addon slot. Neon Free currently includes 100 CU-hours/project/month, 1 GB Postgres storage/project, and 5 GB public network transfer/project; its compute scales to zero after five minutes idle. See [Neon plan limits](https://neon.com/docs/introduction/plans).

This arrangement still does not host Ollama within the two-service limit. The separate Ollama model runtime and durable artifact storage need additional compute/storage capacity or an explicitly designed consolidated deployment. GPU inference is additional usage, not included as free compute.

For a zero-budget preview, use the Vercel frontend, Northflank gateway and AI engine, the scheduled worker job, and external Neon/Upstash free tiers. Keep model inference disabled in the cloud until an Ollama endpoint is provisioned; do not describe the result as a complete model-hosted production deployment.

## Deployment verification gates

1. Confirm the GitHub repository integration can read `maxtronh/CORTEXX-ai-agents-` and the `main` branch.
2. Build each service from the exact context and Dockerfile listed above.
3. Confirm PostgreSQL and Redis addon credentials are injected as private runtime secrets.
4. Confirm the AI engine reports healthy after migrations.
5. Confirm the worker connects to PostgreSQL and Redis and consumes a test job.
6. Confirm Ollama lists the expected installed models and a model chat request completes.
7. Confirm artifact upload, extraction, download, and persistence after an AI-engine restart.
8. Confirm browser authentication, refresh, logout, CORS, and frontend-to-gateway requests.
9. Confirm all CI checks and deployment health checks pass before switching the public frontend.

## Official platform references

- [Northflank pricing](https://northflank.com/pricing)
- [Northflank documentation](https://northflank.com/docs)
- [GitOps on Northflank](https://northflank.com/docs/v1/application/infrastructure-as-code/gitops-on-northflank)
- [GPU workloads](https://northflank.com/docs/v1/application/gpu-workloads/gpus-on-northflank)
