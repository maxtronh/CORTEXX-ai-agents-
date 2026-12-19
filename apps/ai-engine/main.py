from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

from workflows import run_data_quality_workflow
from agent_runtime import AgentTask, execute_agent_task
from cortexx_core.job_api import router as durable_jobs_router
from cortexx_core.identity_api import router as identity_router
from cortexx_core.workbench_api import router as workbench_router
from cortexx_core.artifact_api import router as artifact_router
from model_gateway import router as model_router
from model_catalog_api import router as model_catalog_router
from cortexx_core.persistence.postgres import make_engine, make_session_factory
from cortexx_core.persistence.redis_adapters import create_redis_client
from cortexx_core.security_middleware import AuthenticationRateLimitMiddleware

APP_VERSION = "0.2.1"
LEGACY_API_URL = os.getenv("LEGACY_API_URL", "http://localhost:8000").rstrip("/")
DATA_QUALITY_MAX_BODY_BYTES = 8 * 1024 * 1024


class DataQualityBodyLimitMiddleware:
    """Enforce a hard request-body cap before FastAPI parses JSON."""

    def __init__(self, app, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send) -> None:
        path = scope.get("path", "")
        if scope["type"] != "http" or (
            path not in {"/workflows/data-quality/run", "/agents/execute"} and not path.startswith("/api/")
        ):
            await self.app(scope, receive, send)
            return

        content_length = next(
            (value for key, value in scope.get("headers", []) if key.lower() == b"content-length"),
            None,
        )
        if content_length is not None:
            try:
                if int(content_length) > self.max_bytes:
                    response = Response(status_code=413, content="Request body too large")
                    await response(scope, receive, send)
                    return
            except ValueError:
                response = Response(status_code=400, content="Invalid Content-Length")
                await response(scope, receive, send)
                return

        chunks = bytearray()
        more_body = True
        while more_body:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunks.extend(message.get("body", b""))
            if len(chunks) > self.max_bytes:
                response = Response(status_code=413, content="Request body too large")
                await response(scope, receive, send)
                return
            more_body = message.get("more_body", False)

        body = bytes(chunks)
        delivered = False

        async def replay_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)


@asynccontextmanager
async def lifespan(application: FastAPI):
    engine = make_engine()
    application.state.database_engine = engine
    application.state.session_factory = make_session_factory(engine)
    redis_client = create_redis_client()
    application.state.redis = redis_client
    try:
        yield
    finally:
        await redis_client.aclose()
        await engine.dispose()


app = FastAPI(
    title="TIMELORE AI & Data Plane",
    version=APP_VERSION,
    description="Local-model AI/data service boundary with deterministic execution fallback.",
    lifespan=lifespan,
)
app.include_router(durable_jobs_router)
app.include_router(identity_router)
app.include_router(workbench_router)
app.include_router(artifact_router)
app.include_router(model_router)
app.include_router(model_catalog_router)
app.add_middleware(AuthenticationRateLimitMiddleware)
app.add_middleware(
    DataQualityBodyLimitMiddleware,
    max_bytes=DATA_QUALITY_MAX_BODY_BYTES,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv("WEB_ORIGINS", "http://localhost:5173").split(",")
        if origin.strip()
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "ai-data-plane", "version": APP_VERSION}


class DataQualityRequest(BaseModel):
    records: list[dict[str, Any]] = Field(min_length=1, max_length=10_000)
    source_name: str = Field(default="inline.json", max_length=200)


@app.post("/workflows/data-quality/run")
def execute_data_quality_workflow(payload: DataQualityRequest) -> dict[str, Any]:
    # A sync endpoint is dispatched by FastAPI to its worker thread pool.
    try:
        return run_data_quality_workflow(payload.records, payload.source_name)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/agents/execute")
def execute_independent_agent(payload: AgentTask) -> dict[str, Any]:
    try:
        result = execute_agent_task(payload)
        return result.model_dump()
    except LookupError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/agents")
async def list_agents() -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=5.0) as client:
        try:
            response = await client.get(f"{LEGACY_API_URL}/api/agents")
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=503, detail="Legacy registry unavailable") from exc


@app.api_route("/legacy/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def legacy_compatibility_proxy(path: str, request: Request) -> Response:
    # Fixed upstream origin; request path is never treated as a filesystem path or host.
    url = f"{LEGACY_API_URL}/{path}"
    body = await request.body()
    headers = {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in {"host", "content-length", "connection"}
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=5.0)) as client:
            upstream = await client.request(
                request.method,
                url,
                params=request.query_params,
                content=body,
                headers=headers,
            )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail="Legacy compatibility service unavailable",
        ) from exc
    allowed = {"content-disposition", "content-type", "cache-control"}
    response_headers = {
        key: value for key, value in upstream.headers.items() if key.lower() in allowed
    }
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=response_headers,
    )
