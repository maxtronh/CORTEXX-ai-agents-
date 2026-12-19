from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from cortexx_core.api_auth import authenticated_user
from sqlalchemy import select

from cortexx_core.persistence.postgres import Job, JobRepository, Project, ProjectRepository
from cortexx_core.persistence.redis_adapters import QueueAdapter
from redis.exceptions import RedisError

router = APIRouter(prefix="/api", tags=["durable-jobs"])


async def get_session(request: Request):
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise HTTPException(status_code=503, detail="Persistence is not initialized")
    async with factory() as session:
        yield session


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class ProjectResponse(BaseModel):
    id: str
    name: str
    status: str


class JobCreate(BaseModel):
    job_type: str = Field(min_length=1, max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict)
    max_attempts: int = Field(default=3, ge=1, le=20)


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    owner_id: str
    job_type: str
    status: str
    payload: dict[str, Any]
    result: dict[str, Any] | None
    error_code: str | None
    error_message: str | None
    attempt_count: int
    max_attempts: int
    progress: int
    created_at: Any
    updated_at: Any
    started_at: Any
    completed_at: Any
    cancel_requested_at: Any
    next_attempt_at: Any


@router.post("/projects", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    body: ProjectCreate,
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    project = await ProjectRepository(session).create(owner_id=owner_id, name=body.name)
    return ProjectResponse(id=project.id, name=project.name, status=project.status)


@router.get("/projects", response_model=list[ProjectResponse])
async def list_projects(
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    result = await session.execute(
        select(Project).where(Project.owner_id == owner_id).order_by(Project.updated_at.desc()).limit(100)
    )
    return result.scalars().all()


@router.post("/projects/{project_id}/jobs", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
async def submit_job(
    project_id: str,
    body: JobCreate,
    request: Request,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=200),
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    if len(json.dumps(body.payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")) > 7 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Job payload exceeds 7 MiB")
    if body.job_type not in {"data_quality", "multi_agent"}:
        raise HTTPException(status_code=422, detail="Unsupported job_type")
    try:
        job = await JobRepository(session).create(
            project_id=project_id, owner_id=owner_id, job_type=body.job_type,
            idempotency_key=idempotency_key, payload=body.payload,
            max_attempts=body.max_attempts,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc
    try:
        await QueueAdapter(request.app.state.redis).enqueue(job_id=job.id, job_type=job.job_type)
    except RedisError as exc:
        # The PostgreSQL row is durable; an idempotent client retry republishes its wake-up event.
        raise HTTPException(status_code=503, detail="Job saved but queue dispatch is unavailable; retry with the same Idempotency-Key") from exc
    return JobResponse.model_validate(job)


@router.get("/jobs", response_model=list[JobResponse])
async def list_jobs(
    limit: int = 50,
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    bounded_limit = min(max(limit, 1), 100)
    result = await session.execute(
        select(Job)
        .where(Job.owner_id == owner_id)
        .order_by(Job.created_at.desc())
        .limit(bounded_limit)
    )
    return result.scalars().all()


@router.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: str,
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    job = await JobRepository(session).get_owned(job_id=job_id, owner_id=owner_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobResponse.model_validate(job)


@router.delete("/jobs/{job_id}", response_model=JobResponse)
async def cancel_job(
    job_id: str,
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    job = await JobRepository(session).request_cancel(job_id=job_id, owner_id=owner_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobResponse.model_validate(job)


@router.get("/jobs/{job_id}/events")
async def stream_job_events(
    job_id: str,
    request: Request,
    last_event_id: int = Header(default=0, alias="Last-Event-ID", ge=0),
    owner_id: str = Depends(authenticated_user),
):
    """Stream persisted job lifecycle events using owner-scoped, resumable SSE."""
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is None:
        raise HTTPException(status_code=503, detail="Persistence is not initialized")
    async with session_factory() as session:
        job = await JobRepository(session).get_owned(job_id=job_id, owner_id=owner_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    async def events():
        cursor = last_event_id
        terminal_states = {"completed", "failed", "cancelled"}
        while True:
            if await request.is_disconnected():
                return
            async with session_factory() as session:
                repository = JobRepository(session)
                current = await repository.get_owned(job_id=job_id, owner_id=owner_id)
                if current is None:
                    return
                batch = await repository.list_events(
                    job_id=job_id, owner_id=owner_id, after_id=cursor, limit=100,
                )
                terminal = current.status in terminal_states
            for event in batch:
                cursor = event.id
                payload = {
                    "id": event.id,
                    "job_id": event.job_id,
                    "event_type": event.event_type,
                    "payload": event.payload,
                    "created_at": event.created_at.isoformat(),
                }
                yield (
                    f"id: {event.id}\n"
                    f"event: {event.event_type}\n"
                    f"data: {json.dumps(payload, separators=(',', ':'), ensure_ascii=False)}\n\n"
                )
            if terminal and len(batch) < 100:
                yield (
                    "event: job.terminal\n"
                    f"data: {json.dumps({'status': current.status}, separators=(',', ':'))}\n\n"
                )
                return
            yield ": keep-alive\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
